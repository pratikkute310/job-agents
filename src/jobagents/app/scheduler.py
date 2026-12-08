"""Saved searches, rerun on their own at the profile's times (09:00 and 18:00 IST by default)."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from jobagents.bot.formatting import format_results
from jobagents.domain.profile import Profile
from jobagents.domain.search import SavedSearch
from jobagents.graphs.search import SearchOutcome

# A laptop asleep at 09:00 still runs the search if it wakes within this many seconds.
MISFIRE_GRACE_SECONDS = 30 * 60

logger = logging.getLogger(__name__)


class SavedSearches(Protocol):
    async def list_saved(self) -> list[SavedSearch]: ...

    async def run_saved(self, saved: SavedSearch) -> SearchOutcome: ...


class Sender(Protocol):
    async def send(self, html: str, reply_markup: dict[str, Any] | None = None) -> int: ...


async def run_saved_searches(services: SavedSearches, telegram: Sender) -> int:
    """Run every saved search, one after another; return how many ran.

    A search's results are sent only when there is something to see: a shortlist, an
    error, or the budget running out. One failing search never stops the rest.
    """
    searches = await services.list_saved()
    for search in searches:
        try:
            outcome = await services.run_saved(search)
        except Exception as error:
            logger.exception("saved search #%s failed", search.id)
            await _send(telegram, f"Saved search #{search.id} failed: {type(error).__name__}")
            continue
        if outcome.shortlisted or outcome.errors or outcome.budget_hit:
            await _send(telegram, f"⏰ Saved search #{search.id}\n{format_results(outcome)}")
    return len(searches)


def build_scheduler(profile: Profile, job: Callable[[], Awaitable[int]]) -> AsyncIOScheduler:
    """One daily trigger per saved-search time, in the profile's timezone. Not started."""
    scheduler = AsyncIOScheduler(timezone=profile.timezone)
    for moment in profile.saved_search_times:
        scheduler.add_job(
            job,
            CronTrigger(hour=moment.hour, minute=moment.minute, timezone=profile.timezone),
            id=f"saved-searches-{moment.strftime('%H%M')}",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
        )
    return scheduler


async def _send(telegram: Sender, html: str) -> None:
    try:
        await telegram.send(html)
    except Exception:
        logger.exception("couldn't send a saved search's results")
