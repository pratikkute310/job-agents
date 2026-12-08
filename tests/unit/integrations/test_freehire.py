import httpx
import pytest

from jobagents.integrations.freehire import (
    BASE_URL,
    USER_AGENT,
    FreehireClient,
    FreehireError,
    FreehireIgnored,
)


@pytest.fixture
async def client():
    async with httpx.AsyncClient() as http:
        yield FreehireClient(http)


async def test_search_returns_jobs_and_total(client, respx_mock, load_fixture):
    body = load_fixture("freehire_search.json")
    route = respx_mock.get(f"{BASE_URL}/jobs/search").respond(json=body)
    jobs, total = await client.search_jobs([("cities", "Pune"), ("skills", "nodejs")], 3, 0)
    assert len(jobs) == 3 and total == body["meta"]["total"]
    request = route.calls[0].request
    assert request.headers["User-Agent"] == USER_AGENT
    assert request.url.params.get_list("cities") == ["Pune"]
    assert (request.url.params["limit"], request.url.params["offset"]) == ("3", "0")


async def test_ignored_params_raise_instead_of_returning_the_catalogue(client, respx_mock):
    respx_mock.get(f"{BASE_URL}/jobs/search").respond(
        json={
            "data": [{"title": "x"}],
            "meta": {"total": 9197669, "ignored_params": [{"param": "citys"}]},
        }
    )
    with pytest.raises(FreehireIgnored) as err:
        await client.search_jobs([("citys", "Pune")], limit=10, offset=0)
    assert err.value.params == ["citys"]
    assert "citys" in str(err.value)


async def test_ignored_values_are_reported(client, respx_mock):
    respx_mock.get(f"{BASE_URL}/jobs/search").respond(
        json={"data": [], "meta": {"total": 0, "ignored_values": {"skills": ["nodejss"]}}}
    )
    with pytest.raises(FreehireIgnored) as err:
        await client.search_jobs([("skills", "nodejss")], limit=10, offset=0)
    assert err.value.values == {"skills": ["nodejss"]}
    assert err.value.params == []


async def test_resolve_city_returns_the_canonical_name_once(client, respx_mock):
    route = respx_mock.get(f"{BASE_URL}/geo/cities").respond(
        json={"data": [{"value": "Bengaluru", "country": "in"}]}
    )
    assert await client.resolve_city("bangalore") == "Bengaluru"
    assert await client.resolve_city("Bangalore") == "Bengaluru"
    assert route.call_count == 1
    assert route.calls[0].request.url.params["country"] == "in"


async def test_resolve_city_unknown_is_none(client, respx_mock):
    respx_mock.get(f"{BASE_URL}/geo/cities").respond(json={"data": []})
    assert await client.resolve_city("atlantis") is None


async def test_resolve_redirect_reads_location(client, respx_mock):
    respx_mock.get(f"{BASE_URL}/go/x").respond(
        302, headers={"Location": "https://boards.greenhouse.io/acme/jobs/1"}
    )
    assert await client.resolve_redirect(f"{BASE_URL}/go/x") == (
        "https://boards.greenhouse.io/acme/jobs/1"
    )


async def test_resolve_redirect_keeps_the_url_without_a_redirect(client, respx_mock):
    respx_mock.get("https://acme.com/jobs/1").respond(200, text="ok")
    respx_mock.get("https://acme.com/jobs/2").mock(side_effect=httpx.ConnectError("down"))
    assert await client.resolve_redirect("https://acme.com/jobs/1") == "https://acme.com/jobs/1"
    assert await client.resolve_redirect("https://acme.com/jobs/2") == "https://acme.com/jobs/2"


async def test_http_errors_become_freehire_errors(client, respx_mock):
    respx_mock.get(f"{BASE_URL}/jobs/search").respond(429, json={"error": "slow down"})
    with pytest.raises(FreehireError, match="search failed: 429"):
        await client.search_jobs([("skills", "java")], limit=10, offset=0)


async def test_network_errors_become_freehire_errors(client, respx_mock):
    respx_mock.get(f"{BASE_URL}/jobs/search").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(FreehireError, match="ReadTimeout"):
        await client.search_jobs([("skills", "java")], limit=10, offset=0)
