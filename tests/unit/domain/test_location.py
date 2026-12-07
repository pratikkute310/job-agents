import pytest

from jobagents.domain.location import match_city

TARGETS = ["pune", "bangalore", "hyderabad"]


@pytest.mark.parametrize(
    "text,remote,expected",
    [
        ("Bengaluru, Karnataka, India", False, "bangalore"),
        ("Pune, Maharashtra", False, "pune"),
        ("Hyderabad/Secunderabad", False, "hyderabad"),
        ("Bangalore; Chennai", False, "bangalore"),
        ("Mumbai, India", False, None),
        ("Remote - India", True, "remote-india"),
        ("Remote - India", False, None),
        ("Remote", True, None),
        ("2 Locations", False, "multiple"),
        # beyond the plan's cases
        ("BLR - Whitefield", False, "bangalore"),
        ("Remote - Pune, India", True, "pune"),
        ("Secunderabad, Telangana", False, "hyderabad"),
        ("Ahmedabad, Gujarat", False, None),
    ],
)
def test_match_city(text, remote, expected):
    assert match_city(text, TARGETS, remote) == expected


def test_city_outside_targets_is_not_matched():
    assert match_city("Pune, India", ["bangalore"], False) is None
