"""One key per job posting URL, so the same posting from two sources is stored once."""

from urllib.parse import parse_qsl, urlencode, urlsplit

TRACKING_KEYS = {"src", "ref", "source", "gh_src"}


def canonical_url(url: str) -> str:
    """Host (lowercase, no `www.`) + path (no trailing slash) + the query without tracking
    keys (`utm_*`, `src`, `ref`, `source`, `gh_src`), sorted. Scheme and fragment dropped."""
    parts = urlsplit(url if "://" in url else f"https://{url}")
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    query = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_KEYS
    )
    return f"{host}{path}?{urlencode(query)}" if query else f"{host}{path}"
