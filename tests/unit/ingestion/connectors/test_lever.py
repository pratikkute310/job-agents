from datetime import UTC, datetime

import respx

from jobagents.ingestion.connectors import get_connector, make_client

POSTINGS_URL = "https://api.lever.co/v0/postings/acme"


@respx.mock
async def test_lever_uses_all_locations_and_epoch_ms(company_factory, load_fixture):
    respx.get(POSTINGS_URL, params={"mode": "json"}).respond(
        json=load_fixture("lever_postings.json")
    )
    async with make_client() as c:
        jobs = await get_connector("lever").fetch(company_factory("lever", "acme"), c)
    assert jobs[0].external_id == "5c1a2b3c-0001-4d5e-8f90-123456789abc"
    assert jobs[0].title == "Full Stack Engineer"
    assert jobs[0].location_text == "Bengaluru; Pune"
    assert jobs[0].url == "https://jobs.lever.co/acme/5c1a2b3c-0001-4d5e-8f90-123456789abc"
    assert jobs[0].posted_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert jobs[0].description == "Node.js, React and AWS. 2-4 years of experience."


@respx.mock
async def test_lever_falls_back_to_single_location(company_factory, load_fixture):
    respx.get(POSTINGS_URL, params={"mode": "json"}).respond(
        json=load_fixture("lever_postings.json")
    )
    async with make_client() as c:
        jobs = await get_connector("lever").fetch(company_factory("lever", "acme"), c)
    assert jobs[1].location_text == "Hyderabad"
    assert jobs[1].posted_at == datetime(2026, 12, 4, 8, 30, tzinfo=UTC)
