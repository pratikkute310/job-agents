from datetime import UTC, datetime

from sqlalchemy.exc import OperationalError

from jobagents.app.wiring import AppServices
from jobagents.domain.llm import LlmCall, LlmUsage
from jobagents.domain.search import SearchFilters
from jobagents.graphs.search import SearchDeps
from jobagents.llm.models import HAIKU
from jobagents.storage.jobs import JobStore
from jobagents.storage.llm_calls import LlmCallStore
from jobagents.storage.searches import SearchStore

NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


def deps_for(sessions, profile, jobs=None) -> SearchDeps:
    """Only what the services touch outside a search; the search parts are covered by the
    graph's own tests."""
    return SearchDeps(
        llm=None,
        freehire=None,
        http=None,
        jobs=jobs or JobStore(sessions),
        searches=SearchStore(sessions),
        prefilter=None,
        scorer=None,
        profile=profile,
        companies=[],
        clock=lambda: NOW,
    )


def call(cost: float, at: datetime) -> LlmCall:
    usage = LlmUsage(model=HAIKU, input_tokens=1, output_tokens=1)
    return LlmCall(task="score", usage=usage, cost_usd=cost, at=at)


async def test_status_counts_jobs_this_months_spend_and_saved_searches(sessions, profile):
    calls = LlmCallStore(sessions)
    await calls.record(call(0.25, NOW))
    await calls.record(call(3.00, datetime(2026, 11, 30, 12, 0, tzinfo=UTC)))  # last month, IST
    searches = SearchStore(sessions)
    await searches.add("p", SearchFilters(query="backend"), NOW)
    await searches.save_latest()
    text = await AppServices(deps_for(sessions, profile), calls).status_text()
    assert text.splitlines() == [
        "✅ Running · database ok",
        "Jobs stored: 0 · good fit: 0",
        "AI spend this month: $0.25 of $20.00",
        "Saved searches: 1",
    ]


class BrokenJobs:
    async def count_by_status(self) -> dict[str, int]:
        raise OperationalError("select", {}, Exception("connection refused"))


async def test_status_text_when_the_database_is_down(sessions, profile):
    services = AppServices(deps_for(sessions, profile, BrokenJobs()), LlmCallStore(sessions))
    text = await services.status_text()
    assert "database unreachable" in text and "✅" not in text


async def test_saved_searches_go_through_the_store(sessions, profile):
    services = AppServices(deps_for(sessions, profile), LlmCallStore(sessions))
    assert await services.save_latest() is None
    await SearchStore(sessions).add("backend pune", SearchFilters(query="backend"), NOW)
    saved = await services.save_latest()
    assert saved is not None and [s.id for s in await services.list_saved()] == [saved.id]
    assert await services.unsave(saved.id) and await services.list_saved() == []
    assert services.saved_search_times() == profile.saved_search_times
