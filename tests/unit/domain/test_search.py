from datetime import UTC, datetime

from jobagents.domain.search import SavedSearch, SearchFilters


def test_filters_describe_and_empty():
    f = SearchFilters(
        query="backend engineer",
        skills=["nodejs"],
        cities=["pune"],
        experience_min=2,
        experience_max=6,
    )
    assert f.describe() == "backend engineer · nodejs · Pune · 2–6 yrs · last 7 days"
    assert SearchFilters(cities=["pune"]).is_empty()
    assert not SearchFilters(skills=["java"]).is_empty()


def test_describe_with_partial_experience_and_several_values():
    f = SearchFilters(skills=["nodejs", "java"], cities=["pune", "bangalore"], experience_min=3)
    assert f.describe() == "nodejs, java · Pune, Bangalore · 3+ yrs · last 7 days"
    assert SearchFilters(query="sde", experience_max=4, posted_within_days=3).describe() == (
        "sde · up to 4 yrs · last 3 days"
    )


def test_saved_search_round_trips_its_filters():
    saved = SavedSearch(
        id=1,
        prompt="node jobs in pune",
        filters=SearchFilters(skills=["nodejs"]),
        created_at=datetime(2026, 12, 9, tzinfo=UTC),
    )
    assert SavedSearch.model_validate_json(saved.model_dump_json()) == saved
