from datetime import UTC, datetime

import httpx
import pytest
import respx

from jobagents.ingestion.connectors import get_connector, make_client

JOBS_URL = "https://boards-api.greenhouse.io/v1/boards/acme/jobs"


@respx.mock
async def test_greenhouse_maps_fields(company_factory, load_fixture):
    respx.get(JOBS_URL, params={"content": "true"}).respond(
        json=load_fixture("greenhouse_jobs.json")
    )
    async with make_client() as c:
        jobs = await get_connector("greenhouse").fetch(company_factory("greenhouse", "acme"), c)
    assert [j.external_id for j in jobs] == ["4001", "4002"]
    assert jobs[0].title == "Backend Engineer"
    assert jobs[0].location_text == "Pune, India"
    assert jobs[0].url == "https://job-boards.greenhouse.io/acme/jobs/4001"
    assert jobs[0].posted_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert jobs[1].posted_at == datetime(2026, 12, 5, 9, 0, tzinfo=UTC)  # from updated_at
    assert "Build & ship APIs" in jobs[0].description
    assert "<" not in jobs[0].description


@respx.mock
async def test_greenhouse_error_response_raises(company_factory):
    respx.get(JOBS_URL, params={"content": "true"}).respond(status_code=404)
    async with make_client() as c:
        with pytest.raises(httpx.HTTPStatusError):
            await get_connector("greenhouse").fetch(company_factory("greenhouse", "acme"), c)


def test_unknown_platform_raises_key_error():
    with pytest.raises(KeyError):
        get_connector("taleo")  # type: ignore[arg-type]


async def test_client_identifies_itself_and_times_out():
    async with make_client() as c:
        assert c.headers["User-Agent"] == "job-agents/0.1 (personal job alerts)"
        assert c.timeout.read == 10
        assert c.follow_redirects is True
