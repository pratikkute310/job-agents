"""Map messy job-location text ("Bengaluru, Karnataka, India", "2 Locations") to a target city."""

import re

# Canonical city -> spellings seen on job boards. Cities not listed match by their own name.
CITY_ALIASES: dict[str, list[str]] = {
    "bangalore": ["bangalore", "bengaluru", "blr"],
    "pune": ["pune"],
    "hyderabad": ["hyderabad", "secunderabad", "hyd"],
}

REMOTE_INDIA = "remote-india"
MULTIPLE = "multiple"

_MULTIPLE_LOCATIONS = re.compile(r"^\d+ Locations$", re.IGNORECASE)
_REMOTE = re.compile(r"\bremote\b", re.IGNORECASE)
_INDIA = re.compile(r"\bindia\b", re.IGNORECASE)


def normalise_city_names(cities: list[str]) -> list[str]:
    """Canonical form for city names typed by hand: trimmed, lowercase, blanks dropped."""
    return [c.strip().lower() for c in cities if c.strip()]


def _alias_pattern(city: str) -> re.Pattern[str]:
    aliases = CITY_ALIASES.get(city, [city])
    return re.compile(r"\b(?:" + "|".join(re.escape(a) for a in aliases) + r")\b", re.IGNORECASE)


def match_city(location_text: str, targets: list[str], include_remote_india: bool) -> str | None:
    """Return the target city named earliest in the text, else "multiple", "remote-india" or None.

    "multiple" means a Workday-style "N Locations" label that hides the actual cities.
    """
    text = location_text.strip()
    found: list[tuple[int, str]] = []
    for city in targets:
        match = _alias_pattern(city).search(text)
        if match:
            found.append((match.start(), city))
    if found:
        return min(found)[1]
    if _MULTIPLE_LOCATIONS.match(text):
        return MULTIPLE
    if include_remote_india and _REMOTE.search(text) and _INDIA.search(text):
        return REMOTE_INDIA
    return None
