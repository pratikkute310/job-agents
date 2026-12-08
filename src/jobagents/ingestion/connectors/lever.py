"""Lever job boards: https://github.com/lever/postings-api"""

from datetime import UTC, datetime
from typing import Any

import httpx

from jobagents.domain.models import Company, RawJob

API = "https://api.lever.co/v0/postings"


class Lever:
    async def fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]:
        response = await client.get(f"{API}/{company.board}", params={"mode": "json"})
        response.raise_for_status()
        return [_to_raw_job(posting) for posting in response.json()]


def _to_raw_job(posting: dict[str, Any]) -> RawJob:
    categories = posting.get("categories") or {}
    locations = categories.get("allLocations") or []
    created_ms = posting.get("createdAt")
    return RawJob(
        external_id=posting["id"],
        title=posting["text"],
        location_text="; ".join(locations) if locations else categories.get("location", ""),
        url=posting["hostedUrl"],
        posted_at=datetime.fromtimestamp(created_ms / 1000, tz=UTC) if created_ms else None,
        description=posting.get("descriptionPlain", ""),
    )
