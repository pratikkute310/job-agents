"""Long-poll Telegram for updates and hand each one to the bot, until told to stop."""

import asyncio
import contextlib
import logging

from jobagents.bot.bot import Bot
from jobagents.integrations.telegram import TelegramClient

RETRY_DELAY_SECONDS = 5.0

logger = logging.getLogger(__name__)


async def poll_updates(
    telegram: TelegramClient,
    bot: Bot,
    stop: asyncio.Event,
    timeout: int = 50,  # noqa: ASYNC109 - Telegram's long-poll length
    retry_delay: float = RETRY_DELAY_SECONDS,
) -> None:
    """Every update is handled once: the offset moves past it even when its handler fails.

    A failed fetch (network down, Telegram busy) is logged and retried after `retry_delay`.
    """
    offset: int | None = None
    while not stop.is_set():
        try:
            updates = await telegram.get_updates(offset, timeout)
        except Exception as error:
            logger.warning("Couldn't fetch Telegram updates, retrying: %s", error)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), retry_delay)
            continue
        for update in updates:
            offset = int(update["update_id"]) + 1
            try:
                await bot.handle(update)
            except Exception:
                logger.exception("Update %s failed", update["update_id"])
