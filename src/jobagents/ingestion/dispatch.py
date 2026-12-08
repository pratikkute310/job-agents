"""Which companies a scan tier covers, split into batches for the scan queue."""

from typing import Literal

from jobagents.domain.models import Company

Tier = Literal["watchlist", "normal"]
BATCH_SIZE = 25


def select_companies(companies: list[Company], tier: Tier, overrides: set[str]) -> list[Company]:
    """Companies to scan in this tier.

    Companies you tapped Watch on (`overrides`) move to the watchlist tier.
    """
    if tier == "watchlist":
        return [c for c in companies if c.tier == "watchlist" or c.id in overrides]
    return [c for c in companies if c.tier == "normal" and c.id not in overrides]


def batch_ids(companies: list[Company], size: int = BATCH_SIZE) -> list[list[str]]:
    ids = [c.id for c in companies]
    return [ids[start : start + size] for start in range(0, len(ids), size)]
