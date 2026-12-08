from datetime import UTC, datetime

import respx

from jobagents.ingestion.connectors import get_connector, make_client

BOARD_URL = "https://api.ashbyhq.com/posting-api/job-board/acme"


@respx.mock
async def test_ashby_joins_secondary_locations(company_factory, load_fixture):
    respx.get(BOARD_URL).respond(json=load_fixture("ashby_jobs.json"))
    async with make_client() as c:
        jobs = await get_connector("ashby").fetch(company_factory("ashby", "acme"), c)
    assert [j.location_text for j in jobs] == ["Pune; Bengaluru", "Hyderabad"]
    assert jobs[0].external_id == "9f8e7d6c-0001-4b3a-9c8d-abcdefabcdef"
    assert jobs[0].title == "Software Engineer, Backend"
    assert jobs[0].url == "https://jobs.ashbyhq.com/acme/9f8e7d6c-0001-4b3a-9c8d-abcdefabcdef"
    assert jobs[0].posted_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert jobs[0].description == "TypeScript and Node.js services on AWS."
