import hashlib
import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from jobagents.alerts.fastfilter import FastFilter, in_quiet_hours
from jobagents.domain.profile import Profile

IST = ZoneInfo("Asia/Kolkata")
DAY_NOON_IST = datetime(2026, 12, 8, 12, 0, tzinfo=IST)
RESUMES = {"backend": "python backend fastapi aws", "data": "sql spark airflow"}


class FakeEmbedder:
    """Bag of words hashed into 64 dims, L2-normalised: similar words, similar vectors."""

    def embed(self, texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            vector = np.zeros(64)
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
            norm = np.linalg.norm(vector)
            rows.append(vector / norm if norm else vector)
        return np.array(rows)


@pytest.fixture
def test_profile() -> Profile:
    return Profile(
        title_include=["python"],
        title_exclude=["intern", ".net"],
        my_years=3,
        instant_min_similarity=0.6,
        digest_min_similarity=0.3,
        resumes={},
    )


@pytest.fixture
def f(test_profile) -> FastFilter:
    return FastFilter(test_profile, RESUMES, FakeEmbedder())


def test_strong_backend_match_is_instant(f, make_job):
    d = f.decide(make_job(title="Python Backend Engineer", description="fastapi aws"), DAY_NOON_IST)
    assert d.level == "instant" and d.best_resume == "backend" and d.similarity >= 0.6


def test_excluded_title_dropped(f, make_job):
    d = f.decide(make_job(title="Backend Intern"), DAY_NOON_IST)
    assert (d.level, d.reason) == ("drop", "excluded title")


def test_title_words_match_whole_words(f, make_job):
    internal = f.decide(make_job(title="Python Engineer, Internal Tools"), DAY_NOON_IST)
    dotnet = f.decide(make_job(title="Senior .NET Developer"), DAY_NOON_IST)
    asp = f.decide(make_job(title="ASP.NET Engineer"), DAY_NOON_IST)
    assert internal.reason != "excluded title"
    assert (dotnet.level, dotnet.reason) == ("drop", "excluded title")
    assert (asp.level, asp.reason) == ("drop", "excluded title")


def test_too_senior_dropped(f, make_job):
    d = f.decide(make_job(description="Python backend. 10+ years of experience."), DAY_NOON_IST)
    assert (d.level, d.reason) == ("drop", "experience")


def test_no_include_keyword_goes_to_digest(f, make_job):
    d = f.decide(make_job(title="Backend Engineer", description="python fastapi aws"), DAY_NOON_IST)
    assert d.level == "digest" and d.best_resume == "backend"


def test_low_similarity_dropped(f, make_job):
    d = f.decide(make_job(title="Chef", description="cooking and baking"), DAY_NOON_IST)
    assert (d.level, d.reason) == ("drop", "low similarity")


def test_job_without_city_dropped(f, make_job):
    d = f.decide(make_job(city=""), DAY_NOON_IST)
    assert (d.level, d.reason) == ("drop", "location")


def test_quiet_hours_downgrades_instant(f, make_job):
    late = datetime(2026, 12, 8, 23, 30, tzinfo=IST)
    d = f.decide(make_job(title="Python Backend Engineer", description="fastapi aws"), late)
    assert (d.level, d.reason) == ("digest", "quiet hours")


def test_quiet_hours_wraps_midnight(test_profile):
    def at(hour: int, minute: int) -> bool:
        return in_quiet_hours(datetime(2026, 12, 8, hour, minute, tzinfo=IST), test_profile)

    assert at(6, 59) is True and at(7, 0) is False and at(22, 59) is False and at(23, 0) is True


def test_quiet_hours_use_the_profile_timezone_not_utc(test_profile):
    # 18:00 UTC is 23:30 in India
    assert in_quiet_hours(datetime(2026, 12, 8, 18, 0, tzinfo=UTC), test_profile) is True


def test_no_resumes_means_nothing_matches(test_profile, make_job):
    d = FastFilter(test_profile, {}, FakeEmbedder()).decide(make_job(), DAY_NOON_IST)
    assert (d.level, d.reason, d.best_resume) == ("drop", "low similarity", None)
