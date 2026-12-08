"""SmartRecruiters job boards: https://developers.smartrecruiters.com/docs/posting-api"""

from datetime import datetime
from typing import Any

import httpx

from jobagents.domain.models import Company, RawJob

API = "https://api.smartrecruiters.com/v1/companies"
PAGE_SIZE = 100
# Every target city is in India; big employers list thousands of jobs worldwide.
COUNTRY = "in"
# The API gives ISO country codes; city matching needs "India" to spot "Remote - India".
COUNTRY_NAMES = {"in": "India"}


class SmartRecruiters:
    async def fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]:
        jobs: list[RawJob] = []
        offset = 0
        while True:
            response = await client.get(
                f"{API}/{company.board}/postings",
                params={"limit": PAGE_SIZE, "offset": offset, "country": COUNTRY},
            )
            response.raise_for_status()
            page = response.json()
            postings = page.get("content") or []
            jobs.extend(_to_raw_job(company.board, posting) for posting in postings)
            if not postings or offset + PAGE_SIZE >= page.get("totalFound", 0):
                return jobs
            offset += PAGE_SIZE


def _to_raw_job(board: str, posting: dict[str, Any]) -> RawJob:
    location = posting.get("location") or {}
    code = location.get("country", "")
    country = COUNTRY_NAMES.get(code.lower(), code.upper())
    released = posting.get("releasedDate")
    return RawJob(
        external_id=posting["id"],
        title=posting["name"],
        location_text=(
            f"Remote - {country}"
            if location.get("remote")
            else f"{location.get('city', '')}, {country}"
        ),
        url=f"https://jobs.smartrecruiters.com/{board}/{posting['id']}",
        posted_at=datetime.fromisoformat(released) if released else None,
        description="",
    )
