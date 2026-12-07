"""Core domain models: companies, jobs as fetched, jobs as tracked, and alert decisions."""

from datetime import datetime
from hashlib import blake2b
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from jobagents.domain.location import normalise_city_names

AtsName = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workday"]
Tier = Literal["watchlist", "normal"]

MAX_DESCRIPTION_CHARS = 4000


class Company(BaseModel):
    """A company we watch, and where its jobs are published."""

    # At most 50 chars so `watch:{id}` fits in Telegram's 64-byte callback data.
    id: str = Field(max_length=50)
    name: str
    ats: AtsName
    # The board name on the hiring platform; for Workday, "host|site".
    board: str
    cities: list[str]
    tier: Tier
    # Optional search text sent to the platform (Workday only).
    search: str = ""

    @field_validator("cities")
    @classmethod
    def _normalise_cities(cls, value: list[str]) -> list[str]:
        return normalise_city_names(value)


class RawJob(BaseModel):
    """A job exactly as one hiring platform lists it."""

    external_id: str
    title: str
    location_text: str
    url: str
    posted_at: datetime | None
    description: str = ""

    @field_validator("description")
    @classmethod
    def _truncate_description(cls, value: str) -> str:
        return value[:MAX_DESCRIPTION_CHARS]


class Job(RawJob):
    """A new job we've decided to track, tied to its company and target city."""

    company_id: str
    company_name: str
    source: AtsName
    city: str
    first_seen_at: datetime

    @property
    def key(self) -> str:
        return f"{self.company_id}:{self.external_id}"

    @property
    def key_hash(self) -> str:
        """16 hex chars: short enough for Telegram callback data, stable across runs."""
        return blake2b(self.key.encode(), digest_size=8).hexdigest()


class AlertDecision(BaseModel):
    """What the fast filter decided to do with a job, and why."""

    level: Literal["instant", "digest", "drop"]
    reason: str
    similarity: float
    best_resume: str | None
