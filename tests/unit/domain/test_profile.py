import pytest

from jobagents.domain.location import match_city
from jobagents.domain.profile import Profile


def test_capitalised_target_city_still_matches_its_aliases():
    p = Profile(
        target_cities=["Bangalore", " Pune "],
        title_include=[],
        title_exclude=[],
        my_years=3,
        resumes={},
    )
    assert match_city("Bengaluru, Karnataka, India", p.target_cities, False) == "bangalore"
    assert match_city("Pune, India", p.target_cities, False) == "pune"


def test_years_of_experience_can_be_a_decimal():
    p = Profile(title_include=[], title_exclude=[], my_years=3.5, resumes={})
    assert p.my_years == 3.5


def test_unknown_timezone_is_rejected_when_the_profile_loads():
    with pytest.raises(ValueError):
        Profile(title_include=[], title_exclude=[], my_years=3, resumes={}, timezone="Mars/Base")
