"""Scan a batch of companies: fetch each board, keep jobs in target cities, report the new ones."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from jobagents.domain.location import MULTIPLE, REMOTE_INDIA, match_city
from jobagents.domain.models import Company, Job, RawJob
from jobagents.domain.profile import Profile
from jobagents.ingestion.connectors import get_connector, make_client
from jobagents.storage.snapshot import SnapshotStore

MAX_CONCURRENT_FETCHES = 10
MAX_ERROR_CHARS = 300


@dataclass
class ScanReport:
    new_jobs: list[Job] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)  # company id -> what went wrong


async def scan_batch(
    companies: list[Company],
    profile: Profile,
    store: SnapshotStore,
    now: datetime,
    client: httpx.AsyncClient | None = None,
) -> ScanReport:
    """Scan every company; one company failing (404, timeout, bad JSON) never stops the others."""
    report = ScanReport()
    limit = asyncio.Semaphore(MAX_CONCURRENT_FETCHES)

    async def scan_one(company: Company, http: httpx.AsyncClient) -> None:
        try:
            async with limit:
                raw_jobs = await get_connector(company.ats).fetch(company, http)
            kept = _keep_target_jobs(company, raw_jobs, profile)
            result = store.record(company.id, list(kept), now.date())
            report.new_jobs.extend(
                Job(
                    **kept[job_id][0].model_dump(),
                    company_id=company.id,
                    company_name=company.name,
                    source=company.ats,
                    city=kept[job_id][1],
                    first_seen_at=now,
                )
                for job_id in result.new_ids
            )
        except Exception as error:  # noqa: BLE001 - every failure is reported per company
            report.errors[company.id] = f"{type(error).__name__}: {error}"[:MAX_ERROR_CHARS]

    if client is None:
        async with make_client() as own_client:
            await asyncio.gather(*(scan_one(c, own_client) for c in companies))
    else:
        await asyncio.gather(*(scan_one(c, client) for c in companies))
    return report


def _keep_target_jobs(
    company: Company, raw_jobs: list[RawJob], profile: Profile
) -> dict[str, tuple[RawJob, str]]:
    """external id -> (job, city) for the jobs in a target city (or allowed remote-India)."""
    offices_in_targets = bool(set(company.cities) & set(profile.target_cities))
    kept: dict[str, tuple[RawJob, str]] = {}
    for raw in raw_jobs:
        city = match_city(raw.location_text, profile.target_cities, profile.include_remote_india)
        if city is None or (city == MULTIPLE and not offices_in_targets):
            continue
        if city in profile.target_cities or city in (REMOTE_INDIA, MULTIPLE):
            kept[raw.external_id] = (raw, city)
    return kept
