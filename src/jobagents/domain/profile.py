"""The user's job-search preferences (config/*/profile.yaml). Pure model, no I/O."""

from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, field_validator

from jobagents.domain.location import normalise_city_names


class Profile(BaseModel):
    target_cities: list[str] = ["pune", "bangalore", "hyderabad"]
    include_remote_india: bool = False
    # A title must contain one of these words (case-insensitive) for an instant alert...
    title_include: list[str]
    # ...and none of these, or the job is dropped.
    title_exclude: list[str]
    my_years: float  # e.g. 3.5
    # Drop jobs asking for more than my_years + max_years_gap.
    max_years_gap: int = 2
    # Cosine similarity between the job and the closest resume. bge-small scores real jobs
    # between about 0.54 and 0.75: a wanted title needs instant_min_similarity for an instant
    # alert, any other title needs digest_min_similarity to reach the digest.
    instant_min_similarity: float = 0.62
    digest_min_similarity: float = 0.68
    timezone: str = "Asia/Kolkata"
    # Instant alerts become digest items between quiet_start and quiet_end (wraps midnight).
    quiet_start: time = time(23, 0)
    quiet_end: time = time(7, 0)
    # Resume name -> path relative to the config root.
    resumes: dict[str, str]

    @field_validator("target_cities")
    @classmethod
    def _normalise_target_cities(cls, value: list[str]) -> list[str]:
        # "Bangalore" must find the same aliases (Bengaluru, BLR) as "bangalore".
        return normalise_city_names(value)

    @field_validator("timezone")
    @classmethod
    def _timezone_exists(cls, value: str) -> str:
        # Fail when the profile loads, not later while deciding an alert.
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"unknown timezone {value!r}") from error
        return value
