import json
from datetime import UTC, datetime, timedelta

import respx

from jobagents.ingestion.connectors import get_connector, make_client

JOBS_URL = "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/jobs"
BOARD = "acme.wd5.myworkdayjobs.com|External"


def _postings(start: int, count: int) -> list[dict]:
    return [
        {
            "title": f"Java Developer {n}",
            "externalPath": f"/job/Pune/Java-Developer_JR{n}",
            "locationsText": "Pune, India",
            "postedOn": "Posted 3 Days Ago",
        }
        for n in range(start, start + count)
    ]


@respx.mock
async def test_workday_stops_after_max_pages(company_factory):
    route = respx.post(JOBS_URL).respond(json={"total": 500, "jobPostings": _postings(0, 20)})
    async with make_client() as c:
        jobs = await get_connector("workday").fetch(company_factory("workday", BOARD), c)
    assert route.call_count == 5 and len(jobs) == 100


@respx.mock
async def test_workday_maps_fields_and_sends_the_search_text(company_factory):
    route = respx.post(JOBS_URL).respond(json={"total": 1, "jobPostings": _postings(7, 1)})
    async with make_client() as c:
        jobs = await get_connector("workday").fetch(
            company_factory("workday", BOARD, search="India"), c
        )
    body = json.loads(route.calls[0].request.content)
    assert body == {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": "India"}
    job = jobs[0]
    assert job.external_id == "/job/Pune/Java-Developer_JR7"
    assert job.title == "Java Developer 7"
    assert job.location_text == "Pune, India"
    assert job.url == "https://acme.wd5.myworkdayjobs.com/External/job/Pune/Java-Developer_JR7"
    assert job.posted_at is not None
    assert abs(datetime.now(UTC) - timedelta(days=3) - job.posted_at) < timedelta(minutes=1)


@respx.mock
async def test_workday_keeps_the_first_pages_total(company_factory):
    """Workday reports the total only on the first page; later pages say 0."""
    route = respx.post(JOBS_URL).mock(
        side_effect=[
            respx.MockResponse(json={"total": 45, "jobPostings": _postings(0, 20)}),
            respx.MockResponse(json={"total": 0, "jobPostings": _postings(20, 20)}),
            respx.MockResponse(json={"total": 0, "jobPostings": _postings(40, 5)}),
        ]
    )
    async with make_client() as c:
        jobs = await get_connector("workday").fetch(company_factory("workday", BOARD), c)
    assert route.call_count == 3 and len(jobs) == 45
    offsets = [json.loads(call.request.content)["offset"] for call in route.calls]
    assert offsets == [0, 20, 40]


@respx.mock
async def test_workday_skips_entries_without_a_link_or_title(company_factory):
    # Seen live on Salesforce: one entry without externalPath failed the whole company.
    broken = [{"title": "No link"}, {"externalPath": "/job/x"}, {}]
    respx.post(JOBS_URL).respond(json={"total": 4, "jobPostings": broken + _postings(1, 1)})
    async with make_client() as c:
        jobs = await get_connector("workday").fetch(company_factory("workday", BOARD), c)
    assert [job.title for job in jobs] == ["Java Developer 1"]
