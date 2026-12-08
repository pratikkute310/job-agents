"""Which hiring platform a careers link uses, and turning a list of careers links into companies."""

import re
from urllib.parse import parse_qs, urlparse

from jobagents.domain.models import AtsName, Company

# Workday returns at most 5 pages (100 jobs) per scan, newest first and worldwide unless we search;
# searching "India" keeps those 100 slots for jobs we can actually match.
WORKDAY_DEFAULT_SEARCH = "India"
MAX_ID_LENGTH = 50

_BOARD_HOSTS: dict[str, AtsName] = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "careers.smartrecruiters.com": "smartrecruiters",
    "jobs.smartrecruiters.com": "smartrecruiters",
}
_LOCALE = re.compile(r"^[a-z]{2}-[A-Z]{2}$")  # "en-US" in Workday paths
_NOT_SLUG = re.compile(r"[^a-z0-9]+")


def detect_ats(url: str) -> tuple[AtsName, str] | None:
    """(platform, board) for a careers link, or None if it's not a platform we support."""
    url = url.strip()
    if not url:
        return None
    if "://" not in url:
        url = f"https://{url}"
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    parts = [part for part in parsed.path.split("/") if part]

    if host.endswith(".myworkdayjobs.com"):
        sites = [part for part in parts if not _LOCALE.match(part)]
        return ("workday", f"{host}|{sites[0]}") if sites else None

    ats = _BOARD_HOSTS.get(host)
    if ats is None:
        return None
    if ats == "greenhouse" and parts[:1] == [
        "embed"
    ]:  # boards.greenhouse.io/embed/job_board?for=acme
        board = parse_qs(parsed.query).get("for", [""])[0]
        return (ats, board) if board else None
    return (ats, parts[0]) if parts else None


def build_rows(rows: list[dict[str, str]]) -> tuple[list[Company], list[dict[str, str]]]:
    """Turn rows of name,careers_url,cities,tier[,search] into companies; also return the rest.

    `cities` is `;`-separated. A blank tier means "normal".
    """
    companies: list[Company] = []
    unsupported: list[dict[str, str]] = []
    for row in rows:
        fields = {key: (value or "").strip() for key, value in row.items() if key}
        detected = detect_ats(fields.get("careers_url", ""))
        if detected is None:
            unsupported.append(fields)
            continue
        ats, board = detected
        search = fields.get("search") or (WORKDAY_DEFAULT_SEARCH if ats == "workday" else "")
        companies.append(
            Company.model_validate(
                {
                    "id": _slug(fields.get("name", "")),
                    "name": fields.get("name", ""),
                    "ats": ats,
                    "board": board,
                    "cities": [c for c in fields.get("cities", "").split(";") if c.strip()],
                    "tier": fields.get("tier") or "normal",
                    "search": search,
                }
            )
        )
    return companies, unsupported


def _slug(name: str) -> str:
    return _NOT_SLUG.sub("-", name.lower()).strip("-")[:MAX_ID_LENGTH].strip("-")
