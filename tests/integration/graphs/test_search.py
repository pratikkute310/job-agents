from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np
import pytest

from jobagents.domain.search import SearchFilters
from jobagents.graphs import search as search_graph
from jobagents.graphs.search import SearchDeps, run_search
from jobagents.integrations.freehire import BASE_URL, FreehireClient
from jobagents.llm.client import BudgetExceeded, LlmRefused
from jobagents.search.prefilter import Prefilter
from jobagents.search.prompt import PromptNotUnderstood
from jobagents.search.scoring import ScoreOutput, Scorer
from jobagents.storage.jobs import JobStore
from jobagents.storage.searches import SearchStore
from jobagents.storage.tables import EMBEDDING_DIMENSIONS

NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)
GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards"
RESUMES = {"nodejs": "Node.js AWS Kafka"}


class SameVectorEmbedder:
    """Every text gets the same unit vector, so every job is a perfect match."""

    def embed(self, texts: list[str]) -> np.ndarray:
        vector = np.zeros(EMBEDDING_DIMENSIONS)
        vector[0] = 1.0
        return np.array([vector for _ in texts])


def fh_job(slug: str, title: str, location: str, **extra: Any) -> dict[str, Any]:
    return {
        "public_slug": slug,
        "source": "linkedin",
        "title": title,
        "company": "Acme",
        "location": location,
        "cities": [],
        "skills": ["nodejs", "aws"],
        "apply_url": f"{BASE_URL}/go/{slug}",
        "posted_at": "2026-12-08T10:00:00Z",
        "description": "<p>Build Node.js services on AWS.</p>",
        "enrichment": {"experience_years_min": 2},
        **extra,
    }


def gh_job(job_id: int, title: str, location: str) -> dict[str, Any]:
    return {
        "id": job_id,
        "title": title,
        "location": {"name": location},
        "absolute_url": f"https://job-boards.greenhouse.io/acme/jobs/{job_id}",
        "updated_at": "2026-12-08T08:00:00+05:30",
        "content": "&lt;p&gt;Node.js and AWS&lt;/p&gt;",
    }


def score(value: int) -> ScoreOutput:
    return ScoreOutput(
        score=value,
        reasons=["Node + AWS"],
        base_resume="nodejs",
        missing_skills=[],
        job_keywords=[],
    )


def pune_filters() -> SearchFilters:
    return SearchFilters(query="backend engineer", skills=["nodejs"], cities=["pune"])


@pytest.fixture
async def http():
    async with httpx.AsyncClient() as client:
        yield client


@pytest.fixture
def redirects() -> dict[str, str]:
    """freehire slug -> where its apply link redirects; others go to acme.example.com."""
    return {}


@pytest.fixture
def make_deps(sessions, http, fake_llm, profile, respx_mock, redirects):
    respx_mock.get(f"{BASE_URL}/geo/cities").respond(json={"data": [{"value": "Pune"}]})

    def redirect(request: httpx.Request) -> httpx.Response:
        slug = request.url.path.rsplit("/", 1)[-1]
        location = redirects.get(slug, f"https://acme.example.com/careers/{slug}")
        return httpx.Response(302, headers={"Location": location})

    respx_mock.get(url__startswith=f"{BASE_URL}/go/").mock(side_effect=redirect)

    def _make(companies=()) -> SearchDeps:
        return SearchDeps(
            llm=fake_llm,
            freehire=FreehireClient(http),
            http=http,
            jobs=JobStore(sessions),
            searches=SearchStore(sessions),
            prefilter=Prefilter(profile, RESUMES, SameVectorEmbedder()),
            scorer=Scorer(fake_llm, RESUMES),
            profile=profile,
            companies=list(companies),
            clock=lambda: NOW,
        )

    return _make


def freehire_returns(respx_mock, jobs: list[dict[str, Any]]) -> None:
    respx_mock.get(f"{BASE_URL}/jobs/search").respond(
        json={"data": jobs, "meta": {"total": len(jobs), "limit": 50, "offset": 0}}
    )


async def test_prompt_to_shortlist_end_to_end(make_deps, fake_llm, respx_mock):
    freehire_returns(
        respx_mock,
        [fh_job("a", "Backend Engineer", "Pune, India"), fh_job("b", "Backend Dev", "Chennai")],
    )
    fake_llm.responses = {"prompt_filters": [pune_filters()], "score": [score(84)]}
    deps = make_deps()
    out = await run_search(deps, prompt="node backend pune")
    assert (out.found, out.new, out.kept, out.scored, out.unscored) == (2, 2, 1, 1, 0)
    assert out.shortlisted[0].score.score == 84 and out.filters.cities == ["pune"]
    job = out.shortlisted[0].job
    assert job.apply_url == "https://acme.example.com/careers/a" and job.status == "shortlisted"
    assert await deps.jobs.count_by_status() == {"shortlisted": 1, "dropped": 1}
    assert out.search_id == (await deps.searches.get(out.search_id)).id  # the search is recorded


async def test_low_score_is_stored_but_not_shortlisted(make_deps, fake_llm, respx_mock):
    freehire_returns(respx_mock, [fh_job("a", "Backend Engineer", "Pune")])
    fake_llm.responses = {"prompt_filters": [pune_filters()], "score": [score(55)]}
    deps = make_deps()
    out = await run_search(deps, prompt="p")
    assert out.scored == 1 and out.shortlisted == []
    assert await deps.jobs.count_by_status() == {"scored": 1}


async def test_same_job_from_freehire_and_a_watched_board_is_shown_once(
    make_deps, fake_llm, respx_mock, company_factory, redirects
):
    freehire_returns(respx_mock, [fh_job("acme-be", "Backend Engineer (Node.js)", "Pune")])
    redirects["acme-be"] = "https://job-boards.greenhouse.io/acme/jobs/9?gh_src=fh"
    respx_mock.get(f"{GREENHOUSE}/acme/jobs").respond(
        json={"jobs": [gh_job(9, "Backend Engineer", "Pune, India")]}
    )
    fake_llm.responses = {"prompt_filters": [pune_filters()], "score": [score(84)]}
    deps = make_deps([company_factory("greenhouse", "acme", company_id="acme")])
    out = await run_search(deps, prompt="node backend pune")
    assert out.found == 2 and len(out.shortlisted) == 1
    assert (await deps.jobs.count_by_status())["duplicate"] == 1
    assert out.shortlisted[0].job.ats == "greenhouse"


async def test_watched_jobs_outside_the_requested_cities_are_ignored(
    make_deps, fake_llm, respx_mock, company_factory
):
    freehire_returns(respx_mock, [])
    respx_mock.get(f"{GREENHOUSE}/acme/jobs").respond(
        json={"jobs": [gh_job(1, "Backend Engineer", "Pune"), gh_job(2, "SDE 2", "Bengaluru")]}
    )
    fake_llm.responses = {"prompt_filters": [pune_filters()], "score": [score(80)]}
    deps = make_deps([company_factory("greenhouse", "acme", company_id="acme")])
    out = await run_search(deps, prompt="node backend pune")
    assert out.found == 1 and out.shortlisted[0].job.city == "pune"


async def test_budget_hit_keeps_what_was_scored(make_deps, fake_llm, respx_mock, monkeypatch):
    monkeypatch.setattr(search_graph, "SCORE_CONCURRENCY", 1)
    freehire_returns(
        respx_mock, [fh_job(s, f"Backend Engineer {s}", "Pune") for s in ("a", "b", "c")]
    )
    fake_llm.responses = {
        "prompt_filters": [pune_filters()],
        "score": [score(90), BudgetExceeded("cap reached")],
    }
    out = await run_search(make_deps(), prompt="p")
    assert (out.scored, out.unscored, out.budget_hit) == (1, 2, True)
    assert len(out.shortlisted) == 1
    assert [c["task"] for c in fake_llm.calls].count("score") == 2  # nothing after the cap


async def test_second_run_finds_nothing_new(make_deps, fake_llm, respx_mock):
    freehire_returns(respx_mock, [fh_job("a", "Backend Engineer", "Pune")])
    fake_llm.responses = {"prompt_filters": [pune_filters(), pune_filters()], "score": [score(84)]}
    deps = make_deps()
    await run_search(deps, prompt="p")
    out = await run_search(deps, prompt="p")
    assert out.new == 0 and out.shortlisted == [] and out.found == 1


async def test_freehire_down_still_returns_watched_jobs(
    make_deps, fake_llm, respx_mock, company_factory
):
    respx_mock.get(f"{BASE_URL}/jobs/search").respond(503)
    respx_mock.get(f"{GREENHOUSE}/acme/jobs").respond(
        json={"jobs": [gh_job(1, "Backend Engineer", "Pune")]}
    )
    fake_llm.responses = {"prompt_filters": [pune_filters()], "score": [score(80)]}
    deps = make_deps([company_factory("greenhouse", "acme", company_id="acme")])
    out = await run_search(deps, prompt="p")
    assert len(out.errors) == 1 and "freehire" in out.errors[0]
    assert out.scored == 1 and out.shortlisted[0].job.source == "greenhouse"


async def test_a_saved_search_reuses_its_filters_without_parsing(make_deps, fake_llm, respx_mock):
    freehire_returns(respx_mock, [fh_job("a", "Backend Engineer", "Pune")])
    fake_llm.responses = {"score": [score(84)]}
    deps = make_deps()
    search_id = await deps.searches.add("node pune", pune_filters(), NOW)
    saved = await deps.searches.save_latest()
    out = await run_search(deps, saved=saved)
    assert out.search_id == search_id and out.scored == 1
    assert all(c["task"] != "prompt_filters" for c in fake_llm.calls)


async def test_a_prompt_without_a_role_raises(make_deps, fake_llm, respx_mock):
    fake_llm.responses = {"prompt_filters": [SearchFilters()]}
    with pytest.raises(PromptNotUnderstood):
        await run_search(make_deps(), prompt="hello")


async def test_exactly_one_of_prompt_and_saved(make_deps):
    with pytest.raises(ValueError):
        await run_search(make_deps())


async def test_a_refused_job_is_skipped_and_the_rest_are_scored(
    make_deps, fake_llm, respx_mock, monkeypatch
):
    monkeypatch.setattr(search_graph, "SCORE_CONCURRENCY", 1)
    freehire_returns(respx_mock, [fh_job(s, f"Backend Engineer {s}", "Pune") for s in ("a", "b")])
    fake_llm.responses = {
        "prompt_filters": [pune_filters()],
        "score": [LlmRefused("declined"), score(88)],
    }
    out = await run_search(make_deps(), prompt="p")
    assert (out.scored, out.unscored, out.budget_hit, out.errors) == (1, 1, False, [])


async def test_an_api_failure_stops_scoring_with_one_error_line(
    make_deps, fake_llm, respx_mock, monkeypatch
):
    monkeypatch.setattr(search_graph, "SCORE_CONCURRENCY", 1)
    freehire_returns(
        respx_mock, [fh_job(s, f"Backend Engineer {s}", "Pune") for s in ("a", "b", "c")]
    )
    fake_llm.responses = {
        "prompt_filters": [pune_filters()],
        "score": [score(88), RuntimeError("API down")],
    }
    out = await run_search(make_deps(), prompt="p")
    assert (out.scored, out.unscored, out.errors) == (1, 2, ["scoring stopped: API down"])
    assert [c["task"] for c in fake_llm.calls].count("score") == 2


async def test_jobs_without_a_link_are_not_duplicates_of_each_other(
    make_deps, fake_llm, respx_mock
):
    freehire_returns(
        respx_mock,
        [fh_job(s, f"Backend Engineer {s}", "Pune", apply_url="") for s in ("a", "b")],
    )
    fake_llm.responses = {"prompt_filters": [pune_filters()], "score": [score(80), score(75)]}
    out = await run_search(make_deps(), prompt="p")
    assert out.scored == 2 and len(out.shortlisted) == 2


async def test_jobs_past_the_cap_are_found_again_next_time(
    make_deps, fake_llm, respx_mock, profile
):
    profile.max_scored_per_search = 1
    freehire_returns(respx_mock, [fh_job(s, f"Backend Engineer {s}", "Pune") for s in ("a", "b")])
    fake_llm.responses = {
        "prompt_filters": [pune_filters(), pune_filters()],
        "score": [score(80), score(75)],
    }
    deps = make_deps()
    first = await run_search(deps, prompt="p")
    second = await run_search(deps, prompt="p")
    assert (first.scored, first.unscored) == (1, 1)
    assert (second.new, second.scored, second.unscored) == (1, 1, 0)
    assert await deps.jobs.count_by_status() == {"shortlisted": 2}


async def test_jobs_left_by_a_budget_stop_are_tried_again(
    make_deps, fake_llm, respx_mock, monkeypatch
):
    monkeypatch.setattr(search_graph, "SCORE_CONCURRENCY", 1)
    freehire_returns(respx_mock, [fh_job(s, f"Backend Engineer {s}", "Pune") for s in ("a", "b")])
    fake_llm.responses = {
        "prompt_filters": [pune_filters(), pune_filters()],
        "score": [score(90), BudgetExceeded("cap"), score(88)],
    }
    deps = make_deps()
    await run_search(deps, prompt="p")
    out = await run_search(deps, prompt="p")
    assert (out.new, out.scored) == (1, 1)


async def test_a_refused_job_is_not_offered_again(make_deps, fake_llm, respx_mock):
    freehire_returns(respx_mock, [fh_job("a", "Backend Engineer", "Pune")])
    fake_llm.responses = {
        "prompt_filters": [pune_filters(), pune_filters()],
        "score": [LlmRefused("declined")],
    }
    deps = make_deps()
    await run_search(deps, prompt="p")
    out = await run_search(deps, prompt="p")
    assert out.new == 0
