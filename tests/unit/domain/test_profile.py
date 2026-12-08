from datetime import time

import pytest

from jobagents.domain.location import match_city
from jobagents.domain.profile import Profile


def test_capitalised_target_city_still_matches_its_aliases():
    p = Profile(
        target_cities=["Bangalore", " Pune "],
        title_exclude=[],
        my_years=3,
        resumes={},
    )
    assert match_city("Bengaluru, Karnataka, India", p.target_cities, False) == "bangalore"
    assert match_city("Pune, India", p.target_cities, False) == "pune"


def test_years_of_experience_can_be_a_decimal():
    p = Profile(title_exclude=[], my_years=3.5, resumes={})
    assert p.my_years == 3.5


def test_unknown_timezone_is_rejected_when_the_profile_loads():
    with pytest.raises(ValueError):
        Profile(title_exclude=[], my_years=3, resumes={}, timezone="Mars/Base")


MINIMAL = {"title_exclude": [], "my_years": 3, "resumes": {}}


def test_v4_defaults():
    p = Profile.model_validate(MINIMAL)
    assert p.min_fit_score == 70 and p.max_age_days == 7 and p.max_scored_per_search == 40
    assert p.prefilter_min_similarity == 0.60 and p.llm_monthly_budget_usd == 20.0
    assert p.saved_search_times == [time(9, 0), time(18, 0)]


def test_old_profile_keys_are_ignored():
    old = {**MINIMAL, "title_include": ["x"], "quiet_start": "23:00", "instant_min_similarity": 0.6}
    p = Profile.model_validate(old)
    assert p.min_fit_score == 70 and p.saved_search_times == [time(9, 0), time(18, 0)]
    assert not hasattr(p, "title_include")
