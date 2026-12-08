from datetime import UTC, datetime

import respx

from jobagents.ingestion.connectors import get_connector, make_client

POSTINGS_URL = "https://api.smartrecruiters.com/v1/companies/AcmeInc/postings"


def _posting(n: int, remote: bool = False) -> dict:
    return {
        "id": f"74400{n:05d}",
        "name": f"Backend Engineer {n}",
        "releasedDate": "2026-12-06T10:00:00.000Z",
        "location": {"city": "Pune", "region": "Maharashtra", "country": "in", "remote": remote},
    }


def _page(start: int, count: int, total: int) -> dict:
    return {
        "offset": start,
        "limit": 100,
        "totalFound": total,
        "content": [_posting(n) for n in range(start, start + count)],
    }


@respx.mock
async def test_smartrecruiters_pages_until_total(company_factory):
    first = respx.get(POSTINGS_URL, params__contains={"offset": "0"}).respond(
        json=_page(0, 100, 150)
    )
    second = respx.get(POSTINGS_URL, params__contains={"offset": "100"}).respond(
        json=_page(100, 50, 150)
    )
    async with make_client() as c:
        jobs = await get_connector("smartrecruiters").fetch(
            company_factory("smartrecruiters", "AcmeInc"), c
        )
    assert first.call_count == 1 and second.call_count == 1
    assert len(jobs) == 150
    assert jobs[0].external_id == "7440000000"
    assert jobs[0].title == "Backend Engineer 0"
    assert jobs[0].location_text == "Pune, India"
    assert jobs[0].url == "https://jobs.smartrecruiters.com/AcmeInc/7440000000"
    assert jobs[0].posted_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert jobs[0].description == ""


@respx.mock
async def test_smartrecruiters_remote_location(company_factory):
    page = {"offset": 0, "limit": 100, "totalFound": 1, "content": [_posting(1, remote=True)]}
    respx.get(POSTINGS_URL).respond(json=page)
    async with make_client() as c:
        jobs = await get_connector("smartrecruiters").fetch(
            company_factory("smartrecruiters", "AcmeInc"), c
        )
    assert jobs[0].location_text == "Remote - India"


@respx.mock
async def test_smartrecruiters_stops_on_an_empty_page(company_factory):
    route = respx.get(POSTINGS_URL).respond(
        json={"offset": 0, "limit": 100, "totalFound": 999, "content": []}
    )
    async with make_client() as c:
        jobs = await get_connector("smartrecruiters").fetch(
            company_factory("smartrecruiters", "AcmeInc"), c
        )
    assert jobs == [] and route.call_count == 1


@respx.mock
async def test_smartrecruiters_asks_only_for_jobs_in_india(company_factory):
    """Big employers list thousands of jobs worldwide; India alone is a few pages."""
    route = respx.get(POSTINGS_URL).respond(json=_page(0, 1, 1))
    async with make_client() as c:
        await get_connector("smartrecruiters").fetch(
            company_factory("smartrecruiters", "AcmeInc"), c
        )
    assert route.calls[0].request.url.params["country"] == "in"
