"""Shared pytest fixtures. Task-specific fixtures are added as the Phase 1 plan goes."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def load_fixture() -> Callable[[str], Any]:
    """Load a recorded API response from tests/fixtures/ (JSON parsed, anything else as text)."""

    def _load(name: str) -> Any:
        text = (FIXTURES_DIR / name).read_text(encoding="utf-8")
        return json.loads(text) if name.endswith(".json") else text

    return _load
