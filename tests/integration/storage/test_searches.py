from datetime import UTC, datetime

from jobagents.domain.search import SearchFilters
from jobagents.storage.searches import SearchStore

NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


async def test_save_latest_and_unsave(sessions):
    store = SearchStore(sessions)
    assert await store.save_latest() is None
    await store.add("java in pune", SearchFilters(skills=["java"], cities=["pune"]), NOW)
    second = await store.add("node in bangalore", SearchFilters(skills=["nodejs"]), NOW)
    saved = await store.save_latest()
    assert saved is not None and saved.id == second and saved.prompt == "node in bangalore"
    assert saved.filters == SearchFilters(skills=["nodejs"])
    assert [s.id for s in await store.list_saved()] == [second]
    assert await store.unsave(second) is True
    assert await store.unsave(second) is False
    assert await store.list_saved() == []


async def test_get_returns_a_search_by_id(sessions):
    store = SearchStore(sessions)
    search_id = await store.add("go jobs", SearchFilters(skills=["go"]), NOW)
    found = await store.get(search_id)
    assert found is not None and found.filters.skills == ["go"] and found.created_at == NOW
    assert await store.get(search_id + 1) is None
