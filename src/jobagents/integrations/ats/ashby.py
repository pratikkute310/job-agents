"""Ashby job boards: https://developers.ashbyhq.com/docs/public-job-posting-api"""

from datetime import datetime
from typing import Any

import httpx

from jobagents.domain.models import Company, RawJob

API = "https://api.ashbyhq.com/posting-api/job-board"


class Ashby:
    async def fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]:
        response = await client.get(f"{API}/{company.board}")
        response.raise_for_status()
        return [_to_raw_job(job) for job in response.json()["jobs"]]


def _to_raw_job(job: dict[str, Any]) -> RawJob:
    secondary = [s.get("location", "") for s in job.get("secondaryLocations") or []]
    locations = [loc for loc in [job.get("location", ""), *secondary] if loc]
    published = job.get("publishedAt")
    return RawJob(
        external_id=job["id"],
        title=job["title"],
        location_text="; ".join(locations),
        url=job["jobUrl"],
        posted_at=datetime.fromisoformat(published) if published else None,
        description=job.get("descriptionPlain", ""),
    )
