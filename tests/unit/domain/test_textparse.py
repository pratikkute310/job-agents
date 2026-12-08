from datetime import UTC, datetime, timedelta

import pytest

from jobagents.domain.textparse import (
    html_to_text,
    parse_min_years,
    parse_workday_posted,
    words_pattern,
)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("3+ years of experience", 3),
        ("3-5 years", 3),
        ("3 to 5 years", 3),
        ("minimum 4 years", 4),
        ("at least 2 yrs Python; 6+ years overall", 6),
        ("no experience mentioned", None),
        ("founded 25+ years ago", None),
        # beyond the plan's cases
        ("2–4 years in backend development", 2),
        ("Experience: 10+ Years", 10),
    ],
)
def test_parse_min_years(text, expected):
    assert parse_min_years(text) == expected


def test_html_to_text_handles_greenhouse_double_escaping():
    assert (
        html_to_text("&lt;p&gt;Build &amp;amp; ship&lt;/p&gt;&lt;p&gt;fast&lt;/p&gt;")
        == "Build & ship fast"
    )


def test_html_to_text_keeps_words_apart_across_tags():
    assert html_to_text("<li>Python</li><li>AWS</li>") == "Python AWS"


def test_parse_workday_posted():
    now = datetime(2026, 12, 7, 12, tzinfo=UTC)
    assert parse_workday_posted("Posted Today", now) == now
    assert parse_workday_posted("Posted Yesterday", now) == now - timedelta(days=1)
    assert parse_workday_posted("Posted 3 Days Ago", now) == now - timedelta(days=3)
    assert parse_workday_posted("Posted 30+ Days Ago", now) == now - timedelta(days=30)
    assert parse_workday_posted("soon", now) is None


def test_words_pattern_matches_whole_words_and_symbols():
    pattern = words_pattern(["intern", ".net", "c++", " "])
    assert pattern is not None
    assert not pattern.search("Internal tools") and pattern.search("Backend Intern")
    assert pattern.search("ASP.NET developer") and pattern.search("C++ engineer")
    assert words_pattern([" ", ""]) is None
