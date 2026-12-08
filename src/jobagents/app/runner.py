"""The long-running process: the bot's polling loop (and, from M1, the scheduler)."""

import asyncio
import logging

from jobagents.app.wiring import AppContext
from jobagents.bot.bot import Bot
from jobagents.bot.polling import poll_updates

logger = logging.getLogger(__name__)


async def run_forever(ctx: AppContext, stop: asyncio.Event) -> None:
    """Run until `stop` is set or this task is cancelled (Ctrl+C), then stop the loops."""
    bot = Bot(ctx.telegram, ctx.settings.telegram_chat_id, ctx.services)
    tasks = [
        asyncio.create_task(poll_updates(ctx.telegram, bot, stop)),
        asyncio.create_task(_wake_regularly()),
    ]
    logger.info("Bot is running. Send /status to it on Telegram; Ctrl+C stops it.")
    try:
        await stop.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await bot.aclose()


async def _wake_regularly() -> None:
    """On Windows the selector loop's wait can't be interrupted by Ctrl+C. Waking it every
    second lets the Ctrl+C handler run while the bot sits in a 50-second long poll."""
    while True:  # noqa: ASYNC110 - the periodic wake-up is the point
        await asyncio.sleep(1)
