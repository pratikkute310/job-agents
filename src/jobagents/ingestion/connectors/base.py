"""The shape every hiring-platform connector has, and the HTTP client they share."""

from typing import Protocol

import httpx

from jobagents.domain.models import Company, RawJob

USER_AGENT = "job-agents/0.1 (personal job alerts)"
TIMEOUT_SECONDS = 10.0


class Connector(Protocol):
    """Fetches every job currently listed on one company's board.

    Raises `httpx.HTTPError` when the board can't be read, so the scanner can log it
    and move on instead of mistaking a failed request for an empty board.
    """

    async def fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]: ...


def make_client() -> httpx.AsyncClient:
    """An HTTP client that names itself and gives up on slow boards after 10 seconds."""
    return httpx.AsyncClient(
        timeout=TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    )
