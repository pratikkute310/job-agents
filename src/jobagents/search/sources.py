"""Where jobs come from: freehire's market-wide search, and watched companies' boards."""

import asyncio
import logging
from datetime import datetime
from typing import Any, Protocol

import httpx

from jobagents.domain.location import MULTIPLE, match_city
from jobagents.domain.models import Company, JobCandidate, RawJob
from jobagents.domain.profile import Profile
from jobagents.domain.search import SearchFilters
from jobagents.domain.textparse import html_to_text
from jobagents.integrations.ats import get_connector
from jobagents.integrations.freehire import PAGE_SIZE, FreehireIgnored

BOARD_CONCURRENCY = 10
MAX_ERROR_CHARS = 200

logger = logging.getLogger(__name__)


class FreehireSearch(Protocol):
    """The part of FreehireClient a search needs."""

    async def search_jobs(
        self, params: list[tuple[str, str]], limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]: ...

    async def resolve_city(self, name: str, country: str = "in") -> str | None: ...


def freehire_params(filters: SearchFilters, cities: list[str]) -> list[tuple[str, str]]:
    """Search parameters, newest first. Only cities, never countries: freehire ORs all
    geography together, so adding a country would widen the search to the whole country."""
    params: list[tuple[str, str]] = []
    if filters.query.strip():
        params.append(("q", filters.query.strip()))
    params += [("skills", skill) for skill in dict.fromkeys(filters.skills)]
    params += [("cities", city) for city in cities]
    if filters.experience_min is not None:
        params.append(("experience_years_min", str(filters.experience_min)))
    if filters.experience_max is not None:
        params.append(("experience_years_max", str(filters.experience_max)))
    if filters.experience_min is not None or filters.experience_max is not None:
        # Most postings don't state experience; without this they'd all be dropped.
        params.append(("experience_include_unspecified", "true"))
    params.append(("posted_within_days", str(filters.posted_within_days)))
    params += [("company_type", kind) for kind in filters.company_types]
    params += [("sort", "posted_at"), ("order", "desc")]
    return params


async def freehire_jobs(
    client: FreehireSearch, filters: SearchFilters, profile: Profile, max_results: int = 150
) -> list[JobCandidate]:
    """Up to `max_results` jobs in the target cities, newest first.

    If freehire ignores a filter value (an unknown skill), that value is dropped and the
    search retried once; if nothing to search for would be left, or it happens again, the
    FreehireIgnored error is raised rather than returning unfiltered jobs.
    """
    cities = []
    for name in filters.cities or profile.target_cities:
        resolved = await client.resolve_city(name)
        if resolved is not None and resolved not in cities:
            cities.append(resolved)
    params = freehire_params(filters, cities)
    try:
        raw = await _all_pages(client, params, max_results)
    except FreehireIgnored as error:
        params = _without_ignored(params, error)
        if not any(key in ("q", "skills") for key, _ in params):
            raise
        logger.warning("%s; searching without them", error)
        raw = await _all_pages(client, params, max_results)
    return [_candidate(job, profile) for job in raw]


async def watched_jobs(
    companies: list[Company], profile: Profile, http: httpx.AsyncClient, now: datetime
) -> tuple[list[JobCandidate], dict[str, str]]:
    """Target-city jobs from every watched company's board, and company id -> error for the
    boards that failed. One failing board never stops the others."""
    limit = asyncio.Semaphore(BOARD_CONCURRENCY)
    jobs: list[JobCandidate] = []
    errors: dict[str, str] = {}

    async def scan(company: Company) -> None:
        async with limit:
            try:
                raw_jobs = await get_connector(company.ats).fetch(company, http)
            except Exception as error:  # noqa: BLE001 - every failure is reported per company
                errors[company.id] = f"{type(error).__name__}: {error}"[:MAX_ERROR_CHARS]
                return
        for raw, city in _target_jobs(company, raw_jobs, profile):
            jobs.append(
                JobCandidate(
                    source=company.ats,
                    external_id=raw.external_id,
                    title=raw.title,
                    company=company.name,
                    location_text=raw.location_text,
                    city=city,
                    url=raw.url,
                    posted_at=raw.posted_at,
                    description=raw.description,
                )
            )

    await asyncio.gather(*(scan(company) for company in companies))
    return jobs, errors


async def _all_pages(
    client: FreehireSearch, params: list[tuple[str, str]], max_results: int
) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    while len(jobs) < max_results:
        limit = min(PAGE_SIZE, max_results - len(jobs))
        page, total = await client.search_jobs(params, limit, len(jobs))
        jobs += page[:limit]
        if not page or len(jobs) >= total:
            break
    return jobs


def _without_ignored(
    params: list[tuple[str, str]], error: FreehireIgnored
) -> list[tuple[str, str]]:
    ignored = {key: {v.lower() for v in values} for key, values in error.values.items()}
    return [
        (key, value)
        for key, value in params
        if key not in error.params and value.lower() not in ignored.get(key, set())
    ]


def _candidate(job: dict[str, Any], profile: Profile) -> JobCandidate:
    enrichment = job.get("enrichment") or {}
    location = str(job.get("location") or "")
    return JobCandidate(
        source="freehire",
        external_id=str(job.get("public_slug") or job.get("external_id") or ""),
        origin=str(job.get("source") or ""),
        title=str(job.get("title") or ""),
        company=str(job.get("company") or ""),
        location_text=location,
        city=_city(location, list(job.get("cities") or []), profile),
        url=str(job.get("apply_url") or job.get("url") or ""),
        posted_at=job.get("posted_at"),
        description=html_to_text(str(job.get("description") or "")),
        skills=[str(skill) for skill in job.get("skills") or []],
        experience_min=enrichment.get("experience_years_min"),
    )


def _city(location: str, cities: list[str], profile: Profile) -> str:
    """The target city in the location text, else in freehire's own city list, else ""."""
    targets, remote = profile.target_cities, profile.include_remote_india
    city = match_city(location, targets, remote)
    if city is None or city == MULTIPLE:
        city = match_city(", ".join(cities), targets, remote) or city
    return city or ""


def _target_jobs(
    company: Company, raw_jobs: list[RawJob], profile: Profile
) -> list[tuple[RawJob, str]]:
    """Jobs in a target city (or allowed remote India). A "N Locations" job is kept only
    when the company has an office in a target city."""
    offices_in_targets = bool(set(company.cities) & set(profile.target_cities))
    kept = []
    for raw in raw_jobs:
        city = match_city(raw.location_text, profile.target_cities, profile.include_remote_india)
        if city is None or (city == MULTIPLE and not offices_in_targets):
            continue
        kept.append((raw, city))
    return kept
