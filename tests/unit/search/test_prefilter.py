import hashlib
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pytest

from jobagents.domain.profile import Profile
from jobagents.search.prefilter import Prefilter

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
        title_exclude=["intern", ".net"], my_years=3, prefilter_min_similarity=0.3, resumes={}
    )


@pytest.fixture
def p(test_profile) -> Prefilter:
    return Prefilter(test_profile, RESUMES, FakeEmbedder())


def test_close_match_is_kept(p, make_job):
    r = p.check(make_job(title="Python Backend Engineer", description="fastapi aws"), DAY_NOON_IST)
    assert r.keep and r.reason == "ok" and r.best_resume == "backend" and r.similarity >= 0.3


def test_excluded_title_dropped(p, make_job):
    r = p.check(make_job(title="Backend Intern"), DAY_NOON_IST)
    assert (r.keep, r.reason) == (False, "excluded title")


def test_title_words_match_whole_words(p, make_job):
    internal = p.check(make_job(title="Python Engineer, Internal Tools"), DAY_NOON_IST)
    dotnet = p.check(make_job(title="Senior .NET Developer"), DAY_NOON_IST)
    asp = p.check(make_job(title="ASP.NET Engineer"), DAY_NOON_IST)
    assert internal.reason != "excluded title"
    assert (dotnet.keep, dotnet.reason) == (False, "excluded title")
    assert (asp.keep, asp.reason) == (False, "excluded title")


def test_too_senior_dropped(p, make_job):
    r = p.check(make_job(description="Python backend. 10+ years of experience."), DAY_NOON_IST)
    assert (r.keep, r.reason) == (False, "experience")


def test_low_similarity_dropped(p, make_job):
    r = p.check(make_job(title="Chef", description="cooking and baking"), DAY_NOON_IST)
    assert (r.keep, r.reason) == (False, "low similarity")


def test_job_without_city_dropped(p, make_job):
    r = p.check(make_job(city=""), DAY_NOON_IST)
    assert (r.keep, r.reason) == (False, "location")


def test_no_resumes_means_nothing_matches(test_profile, make_job):
    r = Prefilter(test_profile, {}, FakeEmbedder()).check(make_job(), DAY_NOON_IST)
    assert (r.keep, r.reason, r.best_resume) == (False, "low similarity", None)
