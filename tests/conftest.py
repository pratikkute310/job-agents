"""Shared pytest fixtures. Task-specific fixtures are added as the Phase 1 plan goes."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from jobagents.domain.models import Company, Job

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def fake_aws_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake credentials for every test, so nothing can ever reach a real AWS account."""
    for name in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")


@pytest.fixture
def make_job() -> Callable[..., Job]:
    """Build a Job with sensible defaults; override any field by keyword."""

    def _make(**overrides: Any) -> Job:
        fields: dict[str, Any] = {
            "company_id": "acme",
            "company_name": "Acme",
            "source": "greenhouse",
            "external_id": "123",
            "title": "Backend Engineer",
            "location_text": "Pune, India",
            "url": "https://example.com/1",
            "posted_at": None,
            "description": "Python FastAPI AWS",
            "city": "pune",
            "first_seen_at": datetime(2026, 12, 7, tzinfo=UTC),
        }
        fields.update(overrides)
        return Job(**fields)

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
    ) -> Company:
        return Company.model_validate(
            {
                "id": "acme",
                "name": "Acme",
                "ats": ats,
                "board": board,
                "cities": cities if cities is not None else ["pune"],
                "tier": tier,
                "search": search,
            }
        )

    return _make
