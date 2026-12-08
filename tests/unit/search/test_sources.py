from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from jobagents.domain.search import SearchFilters
from jobagents.integrations.freehire import FreehireIgnored
from jobagents.search.sources import freehire_jobs, freehire_params, watched_jobs

NOW = datetime(2026, 12, 9, tzinfo=UTC)
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards"


def test_params_use_cities_not_countries_and_keep_unspecified_experience():
    p = freehire_params(
        SearchFilters(
            query="backend", skills=["nodejs", "java"], experience_min=2, experience_max=6
        ),
        ["Pune", "Bengaluru"],
    )
    assert ("cities", "Pune") in p and ("cities", "Bengaluru") in p
    assert not any(k == "countries" for k, _ in p)
    assert ("experience_include_unspecified", "true") in p and p.count(("skills", "java")) == 1
    assert ("q", "backend") in p and ("posted_within_days", "7") in p
    assert ("experience_years_min", "2") in p and ("experience_years_max", "6") in p
    assert ("sort", "posted_at") in p and ("order", "desc") in p


def test_params_leave_out_what_isnt_set():
    p = freehire_params(SearchFilters(skills=["go"], company_types=["product"]), [])
    keys = {k for k, _ in p}
    assert "q" not in keys and "cities" not in keys and "experience_include_unspecified" not in keys
    assert ("company_type", "product") in p


class FakeFreehire:
    """Answers searches from `pages`; an exception in the list is raised instead."""

    def __init__(self, pages: list[Any], total: int) -> None:
        self.pages = pages
        self.total = total
        self.calls: list[list[tuple[str, str]]] = []
        self.cities = {"pune": "Pune", "bangalore": "Bengaluru", "hyderabad": "Hyderabad"}

    async def search_jobs(self, params, limit, offset):
        self.calls.append(list(params))
        page = self.pages.pop(0) if self.pages else []
        if isinstance(page, Exception):
            raise page
        return page, self.total

    async def resolve_city(self, name, country="in"):
        return self.cities.get(name)


async def test_unknown_skill_is_dropped_and_the_search_retried(profile, load_fixture):
    jobs = load_fixture("freehire_search.json")["data"]
    client = FakeFreehire([FreehireIgnored([], {"skills": ["nodejss"]}), jobs], total=3)
    filters = SearchFilters(query="backend", skills=["nodejss", "java"])
    found = await freehire_jobs(client, filters, profile)
    assert len(found) == 3
    assert ("skills", "nodejss") in client.calls[0]
    assert ("skills", "nodejss") not in client.calls[1] and ("skills", "java") in client.calls[1]


async def test_a_second_ignore_gives_up(profile):
    error = FreehireIgnored(["citys"], {})
    client = FakeFreehire([error, FreehireIgnored(["other"], {})], total=0)
    with pytest.raises(FreehireIgnored):
        await freehire_jobs(client, SearchFilters(skills=["java"]), profile)


async def test_dropping_the_only_skill_gives_up_instead_of_searching_everything(profile):
    client = FakeFreehire([FreehireIgnored([], {"skills": ["nodejss"]})], total=0)
    with pytest.raises(FreehireIgnored):
        await freehire_jobs(client, SearchFilters(skills=["nodejss"]), profile)
    assert len(client.calls) == 1


async def test_pages_until_the_total(profile, load_fixture):
    job = load_fixture("freehire_search.json")["data"][0]
    client = FakeFreehire([[job] * 50, [job] * 20], total=70)
    found = await freehire_jobs(client, SearchFilters(skills=["java"]), profile, max_results=150)
    assert len(found) == 70 and len(client.calls) == 2


async def test_stops_at_max_results(profile, load_fixture):
    job = load_fixture("freehire_search.json")["data"][0]
    client = FakeFreehire([[job] * 50, [job] * 50, [job] * 50], total=1000)
    found = await freehire_jobs(client, SearchFilters(skills=["java"]), profile, max_results=60)
    assert len(found) == 60 and len(client.calls) == 2


async def test_target_cities_are_resolved_to_freehire_names(profile):
    client = FakeFreehire([[]], total=0)
    await freehire_jobs(client, SearchFilters(skills=["java"]), profile)
    cities = [v for k, v in client.calls[0] if k == "cities"]
    assert cities == ["Pune", "Bengaluru", "Hyderabad"]


async def test_freehire_job_maps_to_a_candidate(profile, load_fixture):
    data = load_fixture("freehire_search.json")["data"]
    client = FakeFreehire([data], total=3)
    job = (await freehire_jobs(client, SearchFilters(skills=["nodejs"]), profile))[0]
    assert job.source == "freehire" and job.external_id == data[0]["public_slug"]
    assert job.origin == data[0]["source"] and job.company == data[0]["company"]
    assert job.city == "bangalore"  # the location text names Bangalore first
    assert job.url.startswith("https://freehire.me/api/v1/go/")
    assert job.skills and "<" not in job.description
    assert job.experience_min == 7 and job.posted_at is not None


async def test_city_falls_back_to_freehire_cities(profile, load_fixture):
    raw = {**load_fixture("freehire_search.json")["data"][0], "location": "3 Locations"}
    raw["cities"] = ["Chennai", "Pune"]
    client = FakeFreehire([[raw]], total=1)
    job = (await freehire_jobs(client, SearchFilters(skills=["java"]), profile))[0]
    assert job.city == "pune"


async def test_one_failing_board_does_not_stop_the_others(
    profile, company_factory, load_fixture, respx_mock
):
    good = company_factory("greenhouse", "acme", company_id="acme")
    bad = company_factory("greenhouse", "broken", company_id="broken-co")
    respx_mock.get(f"{GREENHOUSE}/acme/jobs").respond(json=load_fixture("greenhouse_jobs.json"))
    respx_mock.get(f"{GREENHOUSE}/broken/jobs").respond(500)
    async with httpx.AsyncClient() as http:
        jobs, errors = await watched_jobs([good, bad], profile, http, NOW)
    assert list(errors) == ["broken-co"] and errors["broken-co"].startswith("HTTPStatusError")
    assert jobs and {j.source for j in jobs} == {"greenhouse"}
    assert {j.company for j in jobs} == {"Acme"}
    assert {j.city for j in jobs} <= {"pune", "bangalore", "hyderabad"}
