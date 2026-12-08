from typing import Any

import pytest

from jobagents.bot.bot import Bot

CHAT = "42"
STATUS = "✅ Running · database ok · jobs stored: 3"


class FakeServices:
    async def status_text(self) -> str:
        return STATUS


def update(chat_id: int, text: str | None) -> dict[str, Any]:
    message: dict[str, Any] = {"message_id": 5, "chat": {"id": chat_id}}
    if text is not None:
        message["text"] = text
    return {"update_id": 1, "message": message}


@pytest.fixture
def bot(fake_telegram):
    return Bot(fake_telegram, CHAT, FakeServices())


async def test_bot_ignores_other_chats(bot, fake_telegram):
    await bot.handle(update(chat_id=999, text="/status"))
    assert fake_telegram.sent == []


async def test_status_reply(bot, fake_telegram):
    await bot.handle(update(chat_id=42, text="/status"))
    assert fake_telegram.sent == [STATUS]
    assert "Running" in fake_telegram.sent[0]


async def test_status_with_the_bot_name_suffix(bot, fake_telegram):
    await bot.handle(update(chat_id=42, text="/status@job_agents_bot"))
    assert fake_telegram.sent == [STATUS]


async def test_start_lists_the_commands(bot, fake_telegram):
    await bot.handle(update(chat_id=42, text="/start"))
    assert "/status" in fake_telegram.sent[0]


async def test_unknown_text_gets_the_help(bot, fake_telegram):
    await bot.handle(update(chat_id=42, text="hello"))
    assert "/status" in fake_telegram.sent[0]


async def test_updates_without_text_are_ignored(bot, fake_telegram):
    await bot.handle(update(chat_id=42, text=None))  # a photo or a sticker
    await bot.handle({"update_id": 2, "edited_message": {"chat": {"id": 42}, "text": "/status"}})
    assert fake_telegram.sent == []
