from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

NOW = datetime(2026, 12, 9, tzinfo=UTC)


@pytest.fixture
def job_row_fields() -> Callable[..., dict[str, Any]]:
    """Every non-null `jobs` column with a default; override any by keyword."""

    def _fields(**overrides: Any) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "source": "freehire",
            "external_id": "1",
            "origin": "linkedin",
            "title": "Backend Engineer",
            "company": "Acme",
            "location_text": "Pune",
            "city": "pune",
            "url": "https://example.com/1",
            "description": "",
            "skills": [],
            "first_seen_at": NOW,
            "dedupe_key": "acme|backend engineer|pune",
            "status": "found",
            "status_reason": "",
        }
        fields.update(overrides)
        return fields

    return _fields
