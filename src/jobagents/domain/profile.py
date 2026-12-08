"""The user's job-search preferences (config/*/profile.yaml). Pure model, no I/O."""

from datetime import time

from pydantic import BaseModel, field_validator

from jobagents.domain.location import normalise_city_names


class Profile(BaseModel):
    target_cities: list[str] = ["pune", "bangalore", "hyderabad"]
    include_remote_india: bool = False
    # A title must contain one of these (case-insensitive) for an instant alert...
    title_include: list[str]
    # ...and none of these, or the job is dropped.
    title_exclude: list[str]
    my_years: float  # e.g. 3.5
    # Drop jobs asking for more than my_years + max_years_gap.
    max_years_gap: int = 2
    # Cosine similarity between the job and the best resume.
    instant_min_similarity: float = 0.60
    digest_min_similarity: float = 0.45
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
