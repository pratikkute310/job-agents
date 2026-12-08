"""What a search looks for, and searches saved to run on a schedule."""

from datetime import datetime

from pydantic import BaseModel


class SearchFilters(BaseModel):
    """A prompt turned into filters. Cities are target-city names as in the profile."""

    query: str = ""  # a short role phrase for full-text search, e.g. "backend engineer"
    skills: list[str] = []
    cities: list[str] = []
    experience_min: int | None = None
    experience_max: int | None = None
    posted_within_days: int = 7
    company_types: list[str] = []

    def is_empty(self) -> bool:
        """No role and no skills: searching would return everything."""
        return not self.query.strip() and not self.skills

    def describe(self) -> str:
        """One line for the bot to echo back, e.g. "backend engineer · nodejs · Pune · 2–6 yrs"."""
        parts = []
        if self.query:
            parts.append(self.query)
        if self.skills:
            parts.append(", ".join(self.skills))
        if self.cities:
            parts.append(", ".join(city.title() for city in self.cities))
        if self.company_types:
            parts.append(", ".join(self.company_types))
        low, high = self.experience_min, self.experience_max
        if low is not None and high is not None:
            parts.append(f"{low}–{high} yrs")
        elif low is not None:
            parts.append(f"{low}+ yrs")
        elif high is not None:
            parts.append(f"up to {high} yrs")
        parts.append(f"last {self.posted_within_days} days")
        return " · ".join(parts)


class SavedSearch(BaseModel):
    id: int
    prompt: str
    filters: SearchFilters
    created_at: datetime
