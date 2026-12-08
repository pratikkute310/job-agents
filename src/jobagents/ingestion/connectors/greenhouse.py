"""Greenhouse job boards: https://developers.greenhouse.io/job-board.html"""

from datetime import datetime
from typing import Any

import httpx

from jobagents.domain.models import Company, RawJob
from jobagents.domain.textparse import html_to_text

API = "https://boards-api.greenhouse.io/v1/boards"


class Greenhouse:
    async def fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]:
        response = await client.get(f"{API}/{company.board}/jobs", params={"content": "true"})
        response.raise_for_status()
        return [_to_raw_job(item) for item in response.json()["jobs"]]


def _to_raw_job(item: dict[str, Any]) -> RawJob:
    posted = item.get("first_published") or item.get("updated_at")
    return RawJob(
        external_id=str(item["id"]),
        title=item["title"],
        location_text=(item.get("location") or {}).get("name", ""),
        url=item["absolute_url"],
        posted_at=datetime.fromisoformat(posted) if posted else None,
        description=html_to_text(item.get("content") or ""),
    )
