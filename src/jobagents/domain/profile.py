"""The user's job-search preferences (config/*/profile.yaml). Pure model, no I/O."""

from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, field_validator

from jobagents.domain.location import normalise_city_names


class Profile(BaseModel):
    """Keys from older profiles (title_include, quiet hours, alert thresholds) are ignored."""

    target_cities: list[str] = ["pune", "bangalore", "hyderabad"]
    include_remote_india: bool = False
    # A job whose title has any of these words (case-insensitive, whole word) is dropped.
    title_exclude: list[str]
    my_years: float  # e.g. 3.5
    # Drop jobs asking for more than my_years + max_years_gap.
    max_years_gap: int = 2
    # Cosine similarity (bge-small) between a job and your closest resume; real jobs score
    # about 0.54 to 0.75. Below this, a job is dropped before any paid scoring.
    prefilter_min_similarity: float = 0.60
    # Jobs the scorer rates below this are dropped.
    min_fit_score: int = 70
    # Jobs posted longer ago than this are dropped.
    max_age_days: int = 7
    # At most this many jobs from one search go to the paid scorer, best similarity first.
    max_scored_per_search: int = 40
    # When saved searches run, in `timezone`.
    saved_search_times: list[time] = [time(9, 0), time(18, 0)]
    # Claude spend stops for the month at this amount.
    llm_monthly_budget_usd: float = 20.0
    timezone: str = "Asia/Kolkata"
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
