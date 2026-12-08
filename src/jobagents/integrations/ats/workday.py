"""Workday career sites, through the JSON search API their own pages use.

`company.board` is "{host}|{site}", e.g. "acme.wd5.myworkdayjobs.com|External".
"""

from datetime import UTC, datetime
from typing import Any

import httpx

from jobagents.domain.models import Company, RawJob
from jobagents.domain.textparse import parse_workday_posted

WORKDAY_MAX_PAGES = 5
PAGE_SIZE = 20


class Workday:
    async def fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]:
        host, site = company.board.split("|", 1)
        tenant = host.split(".")[0]
        url = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
        now = datetime.now(UTC)
        jobs: list[RawJob] = []
        total: int | None = None
        for page in range(WORKDAY_MAX_PAGES):
            offset = page * PAGE_SIZE
            body = {
                "appliedFacets": {},
                "limit": PAGE_SIZE,
                "offset": offset,
                "searchText": company.search,
            }
            response = await client.post(url, json=body, headers={"Accept": "application/json"})
            response.raise_for_status()
            data = response.json()
            if total is None:  # Workday reports the total only on the first page
                total = int(data.get("total", 0))
            postings = data.get("jobPostings") or []
            jobs.extend(
                _to_raw_job(host, site, posting, now)
                for posting in postings
                # Some entries have no link or title (seen on Salesforce): skip them, keep the rest.
                if posting.get("externalPath") and posting.get("title")
            )
            if not postings or offset + PAGE_SIZE >= total:
                break
        return jobs


def _to_raw_job(host: str, site: str, posting: dict[str, Any], now: datetime) -> RawJob:
    path = posting["externalPath"]
    return RawJob(
        external_id=path,
        title=posting["title"],
        location_text=posting.get("locationsText", ""),
        url=f"https://{host}/{site}{path}",
        posted_at=parse_workday_posted(posting.get("postedOn", ""), now),
        description="",
    )
