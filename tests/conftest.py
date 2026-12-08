"""Shared pytest fixtures."""

import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jobagents.domain.models import Company, JobCandidate, StoredJob
from jobagents.domain.profile import Profile
from jobagents.storage.db import make_engine, make_sessions, upgrade_database

FIXTURES_DIR = Path(__file__).parent / "fixtures"

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://jobagents:jobagents@localhost:5433/jobagents_test",
)
TABLES = "searches, jobs, scores, llm_calls"

if sys.platform == "win32":
    # psycopg's async mode can't run on the default Proactor loop.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(scope="session")
def db_url() -> str:
    """The test database, migrated to the latest revision once per run."""
    try:
        upgrade_database(TEST_DATABASE_URL)
    except OperationalError:
        pytest.fail("Postgres isn't running: docker compose up -d db", pytrace=False)
    return TEST_DATABASE_URL


@pytest.fixture
async def sessions(db_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Sessions on empty tables: every test starts from a clean database."""
    engine = make_engine(db_url)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    yield make_sessions(engine)
    await engine.dispose()


JOB_DEFAULTS: dict[str, Any] = {
    "source": "greenhouse",
    "external_id": "123",
    "origin": "",
    "title": "Backend Engineer",
    "company": "Acme",
    "location_text": "Pune, India",
    "city": "pune",
    "url": "https://example.com/1",
    "posted_at": None,
    "description": "Python FastAPI AWS",
}


@pytest.fixture
def make_job() -> Callable[..., JobCandidate]:
    """Build a JobCandidate with sensible defaults; override any field by keyword."""

    def _make(**overrides: Any) -> JobCandidate:
        return JobCandidate(**{**JOB_DEFAULTS, **overrides})

    return _make


@pytest.fixture
def make_stored_job() -> Callable[..., StoredJob]:
    """Build a StoredJob (a candidate with an id, status and first-seen time)."""

    def _make(**overrides: Any) -> StoredJob:
        fields = {
            **JOB_DEFAULTS,
            "id": 1,
            "first_seen_at": datetime(2026, 12, 7, tzinfo=UTC),
            "status": "found",
        }
        return StoredJob(**{**fields, **overrides})

    return _make


@pytest.fixture
def load_fixture() -> Callable[[str], Any]:
    """Load a recorded API response from tests/fixtures/ (JSON parsed, anything else as text)."""

    def _load(name: str) -> Any:
        text = (FIXTURES_DIR / name).read_text(encoding="utf-8")
        return json.loads(text) if name.endswith(".json") else text

    return _load


@pytest.fixture
def company_factory() -> Callable[..., Company]:
    """Build a Company on a given hiring platform and board."""

    def _make(
        ats: str,
        board: str,
        cities: list[str] | None = None,
        tier: str = "watchlist",
        search: str = "",
        company_id: str = "acme",
    ) -> Company:
        return Company.model_validate(
            {
                "id": company_id,
                "name": company_id.title(),
                "ats": ats,
                "board": board,
                "cities": cities if cities is not None else ["pune"],
                "tier": tier,
                "search": search,
            }
        )

    return _make


@pytest.fixture
def profile() -> Profile:
    """Targets Pune, Bangalore and Hyderabad (the defaults); no remote jobs."""
    return Profile(title_exclude=["intern"], my_years=3, resumes={})


class FakeTelegram:
    """Records what the bot sends. `batches` are what get_updates returns, in order (an
    exception in the list is raised); once they run out it sets `stop_when_empty`, or waits
    forever like a real long poll."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.markups: list[dict[str, Any] | None] = []
        self.answered: list[tuple[str, str]] = []
        self.batches: list[list[dict[str, Any]] | Exception] = []
        self.offsets: list[int | None] = []
        self.stop_when_empty: asyncio.Event | None = None

    async def send(self, html: str, reply_markup: dict[str, Any] | None = None) -> int:
        self.sent.append(html)
        self.markups.append(reply_markup)
        return len(self.sent)

    async def answer_callback(self, callback_id: str, text: str) -> None:
        self.answered.append((callback_id, text))

    async def get_updates(
        self,
        offset: int | None,
        timeout: int,  # noqa: ASYNC109 - mirrors TelegramClient.get_updates
    ) -> list[dict[str, Any]]:
        self.offsets.append(offset)
        if self.batches:
            batch = self.batches.pop(0)
            if isinstance(batch, Exception):
                raise batch
            return batch
        if self.stop_when_empty is not None:
            self.stop_when_empty.set()
            return []
        await asyncio.Event().wait()
        return []

    async def aclose(self) -> None:
        pass


@pytest.fixture
def fake_telegram() -> FakeTelegram:
    return FakeTelegram()


class FakeLlm:
    """Stands in for AnthropicLlm. `responses[task]` lists answers (or exceptions to raise)
    in call order; every call is recorded in `calls`."""

    def __init__(self) -> None:
        self.responses: dict[str, list[Any]] = {}
        self.calls: list[dict[str, Any]] = []

    async def parse(
        self,
        *,
        task: str,
        model: str,
        system: str,
        user: str,
        output: type[Any],
        effort: str = "low",
        max_tokens: int = 4000,
    ) -> Any:
        self.calls.append(
            {"task": task, "model": model, "system": system, "user": user, "effort": effort}
        )
        queue = self.responses.get(task)
        if not queue:
            raise AssertionError(f"FakeLlm has no answer left for task {task!r}")
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        assert isinstance(answer, output), f"{task}: expected {output.__name__}"
        return answer


@pytest.fixture
def fake_llm() -> FakeLlm:
    return FakeLlm()
