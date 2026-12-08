"""Text helpers for job descriptions: HTML to text, years of experience, Workday post dates."""

import html
import re
from datetime import datetime, timedelta

MAX_PLAUSIBLE_YEARS = 20

# "3+ years", "3-5 years", "3 to 5 yrs", "minimum 4 years": captures the minimum.
_YEARS = re.compile(
    r"\b(\d{1,2})(?:\.\d+)?\s*\+?\s*(?:(?:-|–|to)\s*\d{1,2}\s*\+?\s*)?(?:years?|yrs?)\b",
    re.IGNORECASE,
)
_TAG = re.compile(r"<[^>]+>")
_WHITESPACE = re.compile(r"\s+")
_DAYS_AGO = re.compile(r"^posted\s+(\d+)\+?\s+days?\s+ago$", re.IGNORECASE)


def parse_min_years(text: str) -> int | None:
    """Largest minimum-years requirement in the text, ignoring implausible values (> 20)."""
    values = [int(m.group(1)) for m in _YEARS.finditer(text)]
    plausible = [v for v in values if v <= MAX_PLAUSIBLE_YEARS]
    return max(plausible) if plausible else None


def html_to_text(raw: str) -> str:
    """Plain text from HTML, including Greenhouse's double-escaped content."""
    unescaped = html.unescape(raw)
    without_tags = _TAG.sub(" ", unescaped)
    return _WHITESPACE.sub(" ", html.unescape(without_tags)).strip()


def parse_workday_posted(text: str, now: datetime) -> datetime | None:
    """Workday only gives day-level labels like "Posted 3 Days Ago"; turn them into a datetime."""
    label = text.strip().lower()
    if label == "posted today":
        return now
    if label == "posted yesterday":
        return now - timedelta(days=1)
    match = _DAYS_AGO.match(label)
    if match:
        return now - timedelta(days=int(match.group(1)))
    return None


def words_pattern(terms: list[str]) -> re.Pattern[str] | None:
    """Match any term as a whole word: "intern" not in "Internal", but ".net" in "ASP.NET"."""
    parts = []
    for term in (t.strip().lower() for t in terms):
        if not term:
            continue
        before = r"(?<![a-z0-9])" if term[0].isalnum() else ""
        after = r"(?![a-z0-9])" if term[-1].isalnum() else ""
        parts.append(f"{before}{re.escape(term)}{after}")
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A digit, then digits, spaces, dots, dashes or brackets, ending in a digit. Only runs with
# at least 10 digits count as phone numbers, so year ranges like "2019 - 2024" stay.
_PHONE = re.compile(r"\+?\(?\d[\d \t().-]{8,}\d")


def strip_contact_details(text: str) -> str:
    """Remove email addresses and phone numbers, so they never reach an LLM prompt."""
    text = _EMAIL.sub("[email removed]", text)
    return _PHONE.sub(lambda m: "[phone removed]" if _digits(m.group()) >= 10 else m.group(), text)


def _digits(text: str) -> int:
    return sum(ch.isdigit() for ch in text)
