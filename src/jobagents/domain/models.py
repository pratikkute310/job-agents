"""Domain models: companies, jobs as a platform lists them, jobs a search found, jobs stored."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from jobagents.domain.location import normalise_city_names

AtsName = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workday"]
Tier = Literal["watchlist", "normal"]
JobStatus = Literal["found", "dropped", "kept", "duplicate", "scored", "shortlisted"]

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


class JobCandidate(BaseModel):
    """A job found by a search, from freehire or a watched company's board."""

    source: str  # "freehire", or the hiring platform for a watched company
    external_id: str
    origin: str = ""  # where freehire found it (linkedin, naukri, ...)
    title: str
    company: str
    location_text: str
    city: str  # the matched target city, "" when none matched
    url: str
    posted_at: datetime | None
    description: str = ""
    skills: list[str] = []
    experience_min: int | None = None

    @field_validator("description")
    @classmethod
    def _truncate_description(cls, value: str) -> str:
        return value[:MAX_DESCRIPTION_CHARS]

    @property
    def dedupe_key(self) -> str:
        """The same posting from two sources gets the same key: company | title | city."""
        return f"{_norm(self.company)}|{_norm(self.title)}|{self.city}"


class StoredJob(JobCandidate):
    """A job saved in the database."""

    id: int
    first_seen_at: datetime
    status: JobStatus
    apply_url: str | None = None  # the employer's own page, after freehire's redirect
    ats: str | None = None
    ats_board: str | None = None


_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _norm(text: str) -> str:
    return _NON_ALNUM.sub(" ", text.lower()).strip()
