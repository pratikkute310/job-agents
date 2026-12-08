"""Client for freehire's free job-search API (freehire.me, personal non-commercial use).

freehire silently ignores a filter it doesn't know and reports it in `meta.ignored_params` or
`meta.ignored_values`. Returning those results would mean returning its whole catalogue, so
this client raises FreehireIgnored instead.
"""

from typing import Any
from urllib.parse import urljoin

import httpx

BASE_URL = "https://freehire.me/api/v1"
USER_AGENT = "job-agents/0.1"  # generic on purpose: no name or repo URL
PAGE_SIZE = 50
TIMEOUT_SECONDS = 20.0


class FreehireError(Exception):
    """A freehire call failed."""


class FreehireIgnored(FreehireError):
    """freehire ignored some of the filters, so its results can't be trusted."""

    def __init__(self, params: list[str], values: dict[str, list[str]]) -> None:
        self.params = params
        self.values = values
        parts = []
        if params:
            parts.append("params " + ", ".join(params))
        if values:
            parts.append(
                "values " + "; ".join(f"{key}={', '.join(vals)}" for key, vals in values.items())
            )
        super().__init__("freehire ignored " + " and ".join(parts))


class FreehireClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http
        self._cities: dict[tuple[str, str], str | None] = {}

    async def search_jobs(
        self, params: list[tuple[str, str]], limit: int, offset: int
    ) -> tuple[list[dict[str, Any]], int]:
        """One page of jobs and the total match count. `params` may repeat a key (facets)."""
        query = [*params, ("limit", str(limit)), ("offset", str(offset))]
        body = await self._get_json("search", "/jobs/search", query)
        meta = body.get("meta") or {}
        jobs = [job for job in body.get("data") or [] if isinstance(job, dict)]
        return jobs, int(meta.get("total") or 0)

    async def resolve_city(self, name: str, country: str = "in") -> str | None:
        """freehire's canonical name for a city ("bangalore" -> "Bengaluru"), or None."""
        key = (name.strip().lower(), country)
        if key not in self._cities:
            body = await self._get_json(
                "city lookup", "/geo/cities", [("q", key[0]), ("country", country)]
            )
            rows = [row for row in body.get("data") or [] if isinstance(row, dict)]
            self._cities[key] = str(rows[0]["value"]) if rows and rows[0].get("value") else None
        return self._cities[key]

    async def resolve_redirect(self, url: str) -> str:
        """Where a freehire apply link really points. Without a redirect, `url` itself."""
        try:
            response = await self._http.get(
                url,
                headers={"User-Agent": USER_AGENT},
                follow_redirects=False,
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.HTTPError:
            return url
        location = response.headers.get("Location")
        if response.is_redirect and location:
            return urljoin(url, str(location))
        return url

    async def _get_json(self, what: str, path: str, query: list[tuple[str, str]]) -> dict[str, Any]:
        try:
            response = await self._http.get(
                f"{BASE_URL}{path}",
                params=tuple(query),
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as error:
            raise FreehireError(f"{what} failed: {type(error).__name__}") from None
        if not response.is_success:
            raise FreehireError(f"{what} failed: {response.status_code}")
        try:
            body = response.json()
        except ValueError:
            raise FreehireError(f"{what} failed: the reply isn't JSON") from None
        if not isinstance(body, dict):
            raise FreehireError(f"{what} failed: unexpected reply")
        _raise_if_ignored(body.get("meta") or {})
        return body


def _raise_if_ignored(meta: dict[str, Any]) -> None:
    params = [
        str(item.get("param"))
        for item in meta.get("ignored_params") or []
        if isinstance(item, dict) and item.get("param")
    ]
    raw_values = meta.get("ignored_values") or {}
    values = {
        str(key): [str(v) for v in vals]
        for key, vals in raw_values.items()
        if isinstance(vals, list) and vals
    }
    if params or values:
        raise FreehireIgnored(params, values)
