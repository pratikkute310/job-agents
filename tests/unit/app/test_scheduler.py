from datetime import UTC, datetime, time
from unittest.mock import AsyncMock

from jobagents.app.scheduler import build_scheduler, run_saved_searches
from jobagents.domain.profile import Profile
from jobagents.domain.scoring import JobScore
from jobagents.domain.search import SavedSearch, SearchFilters
from jobagents.graphs.search import ScoredJob, SearchOutcome

FILTERS = SearchFilters(query="backend engineer", cities=["pune"])


def saved(search_id: int) -> SavedSearch:
    return SavedSearch(
        id=search_id, prompt="p", filters=FILTERS, created_at=datetime(2026, 12, 8, tzinfo=UTC)
    )


def outcome(shortlisted: list[ScoredJob] | None = None, **fields) -> SearchOutcome:
    values = {
        "search_id": 1,
        "filters": FILTERS,
        "min_fit_score": 70,
        "found": 5,
        "new": 2,
        "kept": 1,
        "scored": 1,
        "unscored": 0,
        "shortlisted": shortlisted or [],
        "budget_hit": False,
        "errors": [],
    }
    return SearchOutcome(**{**values, **fields})


class FakeServices:
    def __init__(self, results: dict[int, SearchOutcome | Exception]) -> None:
        self.results = results
        self.ran: list[int] = []

    async def list_saved(self) -> list[SavedSearch]:
        return [saved(search_id) for search_id in self.results]

    async def run_saved(self, search: SavedSearch) -> SearchOutcome:
        self.ran.append(search.id)
        result = self.results[search.id]
        if isinstance(result, Exception):
            raise result
        return result


def test_scheduler_has_one_trigger_per_time_in_the_profiles_timezone():
    profile = Profile(title_exclude=[], my_years=3, resumes={})
    scheduler = build_scheduler(profile, job=AsyncMock())
    triggers = sorted(str(job.trigger) for job in scheduler.get_jobs())
    assert triggers == ["cron[hour='18', minute='0']", "cron[hour='9', minute='0']"]
    assert all(str(job.trigger.timezone) == "Asia/Kolkata" for job in scheduler.get_jobs())
    assert all(job.max_instances == 1 and job.coalesce for job in scheduler.get_jobs())


def test_scheduler_follows_the_profile_times():
    profile = Profile(
        title_exclude=[],
        my_years=3,
        resumes={},
        saved_search_times=[time(7, 30)],
        timezone="Europe/London",
    )
    jobs = build_scheduler(profile, job=AsyncMock()).get_jobs()
    assert [str(job.trigger) for job in jobs] == ["cron[hour='7', minute='30']"]
    assert str(jobs[0].trigger.timezone) == "Europe/London"


async def test_saved_searches_run_in_turn_and_send_their_shortlists(fake_telegram, make_stored_job):
    job = ScoredJob(
        job=make_stored_job(title="Backend Engineer"),
        score=JobScore(
            score=84, reasons=["Node"], base_resume="b", keywords_hit=1, keywords_total=2
        ),
    )
    services = FakeServices({3: outcome([job]), 5: outcome([job])})
    assert await run_saved_searches(services, fake_telegram) == 2
    assert services.ran == [3, 5] and len(fake_telegram.sent) == 2
    assert fake_telegram.sent[0].startswith("⏰ Saved search #3\n🔎 backend engineer")
    assert "Backend Engineer" in fake_telegram.sent[0]


async def test_one_failing_saved_search_does_not_stop_the_rest(fake_telegram):
    services = FakeServices({3: RuntimeError("boom"), 5: outcome(errors=["freehire: 503"])})
    assert await run_saved_searches(services, fake_telegram) == 2
    assert fake_telegram.sent[0] == "Saved search #3 failed: RuntimeError"
    assert "freehire: 503" in fake_telegram.sent[1]


async def test_saved_search_with_nothing_new_sends_nothing(fake_telegram):
    services = FakeServices({3: outcome()})
    assert await run_saved_searches(services, fake_telegram) == 1
    assert fake_telegram.sent == []


async def test_a_budget_stop_is_reported_even_without_a_shortlist(fake_telegram):
    services = FakeServices({3: outcome(budget_hit=True, unscored=4)})
    await run_saved_searches(services, fake_telegram)
    assert "Monthly AI budget reached" in fake_telegram.sent[0]


async def test_a_failed_send_does_not_stop_the_rest(fake_telegram):
    services = FakeServices({3: outcome(errors=["x"]), 5: outcome(errors=["y"])})
    sent: list[str] = []
    calls = 0

    async def flaky_send(html: str, reply_markup=None) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("network down")
        sent.append(html)
        return calls

    fake_telegram.send = flaky_send
    assert await run_saved_searches(services, fake_telegram) == 2
    assert len(sent) == 1 and "y" in sent[0]
