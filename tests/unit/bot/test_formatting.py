from datetime import UTC, datetime

import pytest

from jobagents.bot.formatting import (
    MAX_SAFE_CHARS,
    city_label,
    format_results,
    format_saved,
    format_status,
    plain_text,
)
from jobagents.domain.scoring import JobScore
from jobagents.domain.search import SavedSearch, SearchFilters
from jobagents.graphs.search import ScoredJob, SearchOutcome

FILTERS = SearchFilters(
    query="backend engineer",
    skills=["nodejs"],
    cities=["pune"],
    experience_min=2,
    experience_max=6,
)


@pytest.fixture
def scored_job_factory(make_stored_job):
    def _make(score: int = 84, reasons: tuple[str, ...] = ("Node + AWS",), **job) -> ScoredJob:
        return ScoredJob(
            job=make_stored_job(**job),
            score=JobScore(
                score=score,
                reasons=list(reasons),
                base_resume="nodejs",
                keywords_hit=18,
                keywords_total=22,
            ),
        )

    return _make


def outcome_with(jobs: list[ScoredJob], **fields) -> SearchOutcome:
    values = {
        "search_id": 1,
        "filters": FILTERS,
        "min_fit_score": 70,
        "found": 84,
        "new": 31,
        "kept": 12,
        "scored": 12,
        "unscored": 0,
        "shortlisted": jobs,
        "budget_hit": False,
        "errors": [],
    }
    return SearchOutcome(**{**values, **fields})


def test_results_layout(scored_job_factory):
    job = scored_job_factory(
        title="Backend Engineer",
        company="Razorpay",
        city="bangalore",
        apply_url="https://jobs.example.com/1",
        reasons=("Node + AWS Lambda", "payments"),
    )
    lines = format_results(outcome_with([job])).splitlines()
    assert lines[0] == "🔎 backend engineer · nodejs · Pune · 2–6 yrs · last 7 days"
    assert lines[1] == "Found 84 · new 31 · good fit 1"
    assert lines[3] == (
        '1. <a href="https://jobs.example.com/1">Backend Engineer</a> — Razorpay, Bangalore'
        " · fit 84 · 18/22"
    )
    assert lines[4] == "   Node + AWS Lambda; payments"


def test_title_links_to_the_posting_without_an_apply_link(scored_job_factory):
    text = format_results(outcome_with([scored_job_factory(url="https://e.com/a?x=1&y=2")]))
    assert 'href="https://e.com/a?x=1&amp;y=2"' in text


def test_results_are_escaped_and_short(scored_job_factory):
    jobs = [
        scored_job_factory(title=f"C++ & <Go> engineer {i}" + "x" * 300, external_id=str(i))
        for i in range(30)
    ]
    text = format_results(outcome_with(jobs))
    assert "&lt;Go&gt;" in text and "<Go>" not in text
    assert len(text) <= MAX_SAFE_CHARS and "…and" in text and "more" in text


def test_at_most_limit_jobs_are_listed(scored_job_factory):
    jobs = [scored_job_factory(external_id=str(i)) for i in range(12)]
    text = format_results(outcome_with(jobs), limit=10)
    assert "\n10. " in text and "\n11. " not in text and "…and 2 more" in text


def test_budget_note_and_errors_are_shown(scored_job_factory):
    text = format_results(
        outcome_with(
            [scored_job_factory()],
            budget_hit=True,
            unscored=12,
            errors=["freehire: search failed: 503", "board <acme> failed"],
        )
    )
    assert "⚠️ Monthly AI budget reached: 12 jobs weren't scored." in text
    assert "⚠️ freehire: search failed: 503" in text and "board &lt;acme&gt; failed" in text


def test_no_shortlist_says_so():
    text = format_results(outcome_with([], min_fit_score=75))
    assert "No new jobs above fit 75 this time." in text


@pytest.mark.parametrize(
    ("city", "label"),
    [("remote-india", "Remote (India)"), ("multiple", "Multiple locations"), ("pune", "Pune")],
)
def test_city_label(city, label):
    assert city_label(city) == label


def test_saved_searches_are_numbered_with_their_ids():
    created = datetime(2026, 12, 8, tzinfo=UTC)
    searches = [
        SavedSearch(id=4, prompt="a", filters=FILTERS, created_at=created),
        SavedSearch(id=9, prompt="b", filters=SearchFilters(query="sre <ops>"), created_at=created),
    ]
    text = format_saved(searches)
    assert "1. #4 backend engineer · nodejs" in text and "2. #9 sre &lt;ops&gt;" in text
    assert "/unsave" in text
    assert "No saved searches" in format_saved([])


def test_status_shows_counts_spend_and_saved_searches():
    text = format_status({"shortlisted": 3, "dropped": 9}, 0.4213, 20.0, 2)
    assert text.splitlines() == [
        "✅ Running · database ok",
        "Jobs stored: 12 · good fit: 3",
        "AI spend this month: $0.42 of $20.00",
        "Saved searches: 2",
    ]


def test_plain_text_keeps_links_and_unescapes():
    html = '1. <a href="https://e.com/a?x=1&amp;y=2">C++ &amp; Go</a> — <b>Acme</b>'
    assert plain_text(html) == "1. C++ & Go (https://e.com/a?x=1&y=2) — Acme"
