"""One search, as a LangGraph pipeline: a prompt (or saved search) in, a shortlist out.

parse -> fetch -> store -> prefilter -> resolve -> score

- parse: the prompt becomes filters (one cheap LLM call) and the search is recorded.
- fetch: freehire's market-wide search and the watched companies' boards, together.
  A failing source adds a line to `errors`; the other one still counts.
- store: jobs seen before (from any source) are skipped.
- prefilter: free local rules drop most jobs before any paid call.
- resolve: freehire links are followed to the real apply page, whose platform is
  recorded; a job whose link another job already has is a duplicate and leaves the run.
- score: the closest jobs to your resumes are rated, a few at a time, until the cap or
  the monthly budget is reached. Jobs the scorer never got to (past the cap, or after
  the budget or the API stopped it) are forgotten, so a later search finds them again.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, TypedDict
from urllib.parse import urlparse

import httpx
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel

from jobagents.domain.location import MULTIPLE, REMOTE_INDIA
from jobagents.domain.models import Company, JobCandidate, JobStatus, StoredJob
from jobagents.domain.profile import Profile
from jobagents.domain.scoring import JobScore
from jobagents.domain.search import SavedSearch, SearchFilters
from jobagents.integrations.ats.detect import detect_ats
from jobagents.integrations.freehire import FreehireClient
from jobagents.llm.client import BudgetExceeded, Llm, LlmError
from jobagents.search.prefilter import Prefilter
from jobagents.search.prompt import parse_prompt
from jobagents.search.scoring import Scorer
from jobagents.search.sources import freehire_jobs, watched_jobs
from jobagents.storage.jobs import JobStore
from jobagents.storage.searches import SearchStore

RESOLVE_CONCURRENCY = 5
SCORE_CONCURRENCY = 5
FREEHIRE_HOST = "freehire.me"

logger = logging.getLogger(__name__)


class ScoredJob(BaseModel):
    job: StoredJob
    score: JobScore


class SearchOutcome(BaseModel):
    search_id: int
    filters: SearchFilters
    min_fit_score: int  # the shortlist's threshold
    found: int
    new: int
    kept: int
    scored: int
    unscored: int
    shortlisted: list[ScoredJob]  # score >= min_fit_score, best first
    budget_hit: bool
    errors: list[str]


@dataclass
class SearchDeps:
    llm: Llm
    freehire: FreehireClient
    http: httpx.AsyncClient
    jobs: JobStore
    searches: SearchStore
    prefilter: Prefilter
    scorer: Scorer
    profile: Profile
    companies: list[Company]
    clock: Callable[[], datetime]


class SearchState(TypedDict, total=False):
    prompt: str | None
    saved: SavedSearch | None
    search_id: int
    filters: SearchFilters
    found: list[JobCandidate]
    new: list[StoredJob]
    kept: list[tuple[StoredJob, float]]  # each with its similarity to the closest resume
    linked: list[tuple[StoredJob, float]]  # kept, minus duplicates
    scored: list[ScoredJob]
    budget_hit: bool
    errors: list[str]


Graph = CompiledStateGraph[SearchState, None, SearchState, SearchState]


async def run_search(
    deps: SearchDeps, *, prompt: str | None = None, saved: SavedSearch | None = None
) -> SearchOutcome:
    """Run one search from a new prompt or a saved search (exactly one of the two).

    Raises PromptNotUnderstood when the prompt names no role or skill.
    """
    if (prompt is None) == (saved is None):
        raise ValueError("pass exactly one of prompt and saved")
    state: dict[str, Any] = await build_search_graph(deps).ainvoke(
        {"prompt": prompt, "saved": saved}
    )
    scored: list[ScoredJob] = state["scored"]
    shortlisted = sorted(
        (job for job in scored if job.score.score >= deps.profile.min_fit_score),
        key=lambda job: job.score.score,
        reverse=True,
    )
    return SearchOutcome(
        search_id=state["search_id"],
        filters=state["filters"],
        min_fit_score=deps.profile.min_fit_score,
        found=len(state["found"]),
        new=len(state["new"]),
        kept=len(state["kept"]),
        scored=len(scored),
        unscored=len(state["linked"]) - len(scored),
        shortlisted=shortlisted,
        budget_hit=state["budget_hit"],
        errors=state["errors"],
    )


def build_search_graph(deps: SearchDeps) -> Graph:
    async def parse(state: SearchState) -> SearchState:
        saved = state.get("saved")
        if saved is not None:
            return {"search_id": saved.id, "filters": saved.filters}
        prompt = state.get("prompt") or ""
        filters = await parse_prompt(prompt, deps.llm, deps.profile)
        return {
            "search_id": await deps.searches.add(prompt, filters, deps.clock()),
            "filters": filters,
        }

    async def fetch(state: SearchState) -> SearchState:
        filters, now = state["filters"], deps.clock()
        (market, market_errors), (boards, board_errors) = await asyncio.gather(
            _from_freehire(deps, filters), _from_boards(deps, filters, now)
        )
        return {"found": market + boards, "errors": market_errors + board_errors}

    async def store(state: SearchState) -> SearchState:
        return {"new": await deps.jobs.add_new(state["found"], deps.clock())}

    async def prefilter(state: SearchState) -> SearchState:
        now = deps.clock()
        kept: list[tuple[StoredJob, float]] = []
        for job in state["new"]:
            # Embedding is CPU work: off the event loop, so the bot keeps answering.
            result = await asyncio.to_thread(deps.prefilter.check, job, now)
            if not result.keep:
                await deps.jobs.mark(job.id, "dropped", result.reason)
                continue
            await deps.jobs.mark(job.id, "kept")
            await deps.jobs.set_embedding(
                job.id, await asyncio.to_thread(deps.prefilter.embed, job)
            )
            kept.append((job.model_copy(update={"status": "kept"}), result.similarity))
        return {"kept": kept}

    async def resolve(state: SearchState) -> SearchState:
        limit = asyncio.Semaphore(RESOLVE_CONCURRENCY)

        async def final_url(job: StoredJob) -> str:
            if urlparse(job.url).hostname != FREEHIRE_HOST:
                return job.url
            async with limit:
                return await deps.freehire.resolve_redirect(job.url)

        kept = state["kept"]
        urls = await asyncio.gather(*(final_url(job) for job, _ in kept))
        linked: list[tuple[StoredJob, float]] = []
        # Links are stored one at a time in the order found, so of two copies of a job the
        # first found is the one kept.
        for (job, similarity), url in zip(kept, urls, strict=True):
            if not url:  # nothing to compare; it can't duplicate anything
                linked.append((job, similarity))
                continue
            ats, board = detect_ats(url) or (None, None)
            if await deps.jobs.set_link(job.id, url, ats, board):
                update = {"apply_url": url, "ats": ats, "ats_board": board}
                linked.append((job.model_copy(update=update), similarity))
        return {"linked": linked}

    async def score(state: SearchState) -> SearchState:
        ranked = sorted(state["linked"], key=lambda pair: pair[1], reverse=True)
        to_score = [job for job, _ in ranked[: deps.profile.max_scored_per_search]]
        limit = asyncio.Semaphore(SCORE_CONCURRENCY)
        stop = asyncio.Event()
        scored: list[ScoredJob] = []
        finished: set[int] = set()  # scored, or skipped for good (refused, unusable answer)
        problems: list[str] = []
        budget_hit = False

        async def score_one(job: StoredJob) -> None:
            nonlocal budget_hit
            async with limit:
                if stop.is_set():
                    return
                try:
                    result = await deps.scorer.score(job)
                except BudgetExceeded:
                    budget_hit = True
                    stop.set()
                    return
                except LlmError as error:  # refused, or an unusable answer: skip this one
                    logger.warning("job %s wasn't scored: %s", job.id, _describe(error))
                    finished.add(job.id)
                    return
                except Exception as error:  # an API failure the SDK's retries didn't fix
                    logger.exception("scoring stopped at job %s", job.id)
                    if not stop.is_set():
                        problems.append(f"scoring stopped: {_describe(error)}")
                    stop.set()
                    return
                status: JobStatus = (
                    "shortlisted" if result.score >= deps.profile.min_fit_score else "scored"
                )
                await deps.jobs.save_score(job.id, result, deps.scorer.model)
                await deps.jobs.mark(job.id, status)
                finished.add(job.id)
                scored.append(
                    ScoredJob(job=job.model_copy(update={"status": status}), score=result)
                )

        await asyncio.gather(*(score_one(job) for job in to_score))
        await deps.jobs.forget([job.id for job, _ in ranked if job.id not in finished])
        return {"scored": scored, "budget_hit": budget_hit, "errors": state["errors"] + problems}

    graph = StateGraph(SearchState)
    steps = [
        ("parse", parse),
        ("fetch", fetch),
        ("store", store),
        ("prefilter", prefilter),
        ("resolve", resolve),
        ("score", score),
    ]
    previous = START
    for name, node in steps:
        graph.add_node(name, node)
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    return graph.compile()


async def _from_freehire(
    deps: SearchDeps, filters: SearchFilters
) -> tuple[list[JobCandidate], list[str]]:
    try:
        return await freehire_jobs(deps.freehire, filters, deps.profile), []
    except Exception as error:  # one source failing never stops the other
        logger.warning("freehire search failed: %s", _describe(error))
        return [], [f"freehire: {_describe(error)}"]


async def _from_boards(
    deps: SearchDeps, filters: SearchFilters, now: datetime
) -> tuple[list[JobCandidate], list[str]]:
    if not deps.companies:
        return [], []
    try:
        jobs, failed = await watched_jobs(deps.companies, deps.profile, deps.http, now)
    except Exception as error:
        logger.exception("watched company boards failed")
        return [], [f"company boards: {_describe(error)}"]
    jobs = [job for job in jobs if _asked_for(job, filters, now)]
    if not failed:
        return jobs, []
    details = "; ".join(f"{company} ({error})" for company, error in sorted(failed.items()))
    return jobs, [f"{len(failed)} company board(s) failed: {details}"]


def _asked_for(job: JobCandidate, filters: SearchFilters, now: datetime) -> bool:
    """Boards list every job in your target cities; keep the ones this search asked for.
    Multi-city and remote jobs can't be ruled out by city, so they stay."""
    if filters.cities and job.city not in {*filters.cities, MULTIPLE, REMOTE_INDIA}:
        return False
    return job.posted_at is None or now - job.posted_at <= timedelta(
        days=filters.posted_within_days
    )


def _describe(error: BaseException) -> str:
    return str(error) or type(error).__name__
