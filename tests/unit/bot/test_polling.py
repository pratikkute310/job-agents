import asyncio
import logging
from typing import Any

from jobagents.bot.polling import poll_updates
from jobagents.integrations.telegram import TelegramError


class RecordingBot:
    """Fails on update 7, handles the rest."""

    def __init__(self) -> None:
        self.seen: list[int] = []

    async def handle(self, update: dict[str, Any]) -> None:
        self.seen.append(update["update_id"])
        if update["update_id"] == 7:
            raise RuntimeError("boom")


async def test_polling_survives_a_handler_error_and_advances_the_offset(fake_telegram, caplog):
    stop = asyncio.Event()
    fake_telegram.stop_when_empty = stop
    fake_telegram.batches = [[{"update_id": 7}], [{"update_id": 8}]]
    bot = RecordingBot()
    with caplog.at_level(logging.ERROR, logger="jobagents.bot.polling"):
        await asyncio.wait_for(poll_updates(fake_telegram, bot, stop, timeout=1), 5)
    assert bot.seen == [7, 8]
    assert fake_telegram.offsets == [None, 8, 9]  # update 7 is never fetched twice
    assert "boom" in caplog.text


async def test_polling_retries_after_a_telegram_error(fake_telegram, caplog):
    stop = asyncio.Event()
    fake_telegram.stop_when_empty = stop
    fake_telegram.batches = [TelegramError("getUpdates failed: 502"), [{"update_id": 3}]]
    bot = RecordingBot()
    with caplog.at_level(logging.WARNING, logger="jobagents.bot.polling"):
        await asyncio.wait_for(
            poll_updates(fake_telegram, bot, stop, timeout=1, retry_delay=0.01), 5
        )
    assert bot.seen == [3]
    assert "502" in caplog.text


async def test_polling_stops_promptly_while_waiting_to_retry(fake_telegram):
    stop = asyncio.Event()
    fake_telegram.batches = [TelegramError("getUpdates failed: 502")]
    asyncio.get_running_loop().call_later(0.05, stop.set)
    await asyncio.wait_for(
        poll_updates(fake_telegram, RecordingBot(), stop, timeout=1, retry_delay=60), 2
    )
