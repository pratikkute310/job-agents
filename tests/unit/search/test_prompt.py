import pytest

from jobagents.domain.search import SearchFilters
from jobagents.llm.models import HAIKU
from jobagents.search.prompt import PromptNotUnderstood, parse_prompt


async def test_prompt_without_a_role_is_not_understood(fake_llm, profile):
    fake_llm.responses["prompt_filters"] = [SearchFilters()]
    with pytest.raises(PromptNotUnderstood):
        await parse_prompt("hi", fake_llm, profile)


async def test_unknown_cities_fall_back_to_the_profile(fake_llm, profile):
    fake_llm.responses["prompt_filters"] = [SearchFilters(query="backend", cities=["Chennai"])]
    filters = await parse_prompt("backend roles in chennai", fake_llm, profile)
    assert filters.cities == profile.target_cities


async def test_city_aliases_map_to_target_cities(fake_llm, profile):
    answer = SearchFilters(skills=["java"], cities=["Bengaluru", "BLR", "Chennai"])
    fake_llm.responses["prompt_filters"] = [answer]
    filters = await parse_prompt("java in bengaluru", fake_llm, profile)
    assert filters.cities == ["bangalore"]


async def test_the_call_uses_haiku_and_states_the_defaults(fake_llm, profile):
    fake_llm.responses["prompt_filters"] = [SearchFilters(query="backend engineer")]
    await parse_prompt("backend jobs", fake_llm, profile)
    call = fake_llm.calls[0]
    assert (call["task"], call["model"], call["effort"]) == ("prompt_filters", HAIKU, "low")
    assert call["user"] == "backend jobs"
    # the profile fixture: 3 years, gap 2, Pune/Bangalore/Hyderabad, 7 days
    assert "2 and 5" in call["system"] and "pune, bangalore, hyderabad" in call["system"]
    assert "7" in call["system"]
