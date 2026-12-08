"""Turn a request like "backend Node.js roles in Pune, 2-5 years" into search filters."""

from math import ceil, floor

from jobagents.domain.location import match_city
from jobagents.domain.profile import Profile
from jobagents.domain.search import SearchFilters
from jobagents.llm.client import Llm
from jobagents.llm.models import HAIKU

COMPANY_TYPES = "product, startup, outsource, outstaff, agency, inhouse, government"


class PromptNotUnderstood(Exception):
    """The request names no role and no skill, so there is nothing to search for."""


async def parse_prompt(prompt: str, llm: Llm, profile: Profile) -> SearchFilters:
    filters = await llm.parse(
        task="prompt_filters",
        model=HAIKU,
        system=_system(profile),
        user=prompt,
        output=SearchFilters,
        effort="low",
        max_tokens=2000,
    )
    filters = filters.model_copy(update={"cities": _target_cities(filters.cities, profile)})
    if filters.is_empty():
        raise PromptNotUnderstood(
            "I couldn't find a role or a skill in that. Try something like "
            "/find backend Node.js jobs in Pune"
        )
    return filters


def _target_cities(cities: list[str], profile: Profile) -> list[str]:
    """Each named city mapped to a target city (Bengaluru -> bangalore); cities that aren't
    targets are dropped, and with none left, all target cities are searched."""
    kept: list[str] = []
    for city in cities:
        target = match_city(city, profile.target_cities, include_remote_india=False)
        if target in profile.target_cities and target not in kept:
            kept.append(target)
    return kept or list(profile.target_cities)


def _system(profile: Profile) -> str:
    low = max(0, floor(profile.my_years) - 1)
    high = ceil(profile.my_years + profile.max_years_gap)
    targets = ", ".join(profile.target_cities)
    return f"""You turn a job seeker's request into search filters for a job board.

The seeker has {profile.my_years:g} years of experience and is looking in: {targets}.

Fill the fields like this:
- query: a short role phrase of 1 to 4 words, for example "backend engineer". Leave it \
empty if the request names only technologies.
- skills: technologies the request names or clearly implies, as lowercase slugs without dots \
or spaces (Node.js -> nodejs, Spring Boot -> spring-boot, C# -> csharp, Go -> go). Don't add \
skills the request doesn't imply.
- cities: the cities the request names. If it names none, use: {targets}.
- experience_min and experience_max: the years of experience asked for. If the request \
doesn't say, use {low} and {high}.
- posted_within_days: how recent the jobs must be. If the request doesn't say, use \
{profile.max_age_days}.
- company_types: only when the request asks for a kind of company. Allowed values: \
{COMPANY_TYPES}.

If the request isn't about finding jobs, leave query and skills empty."""
