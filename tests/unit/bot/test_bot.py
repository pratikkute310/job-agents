import asyncio
from datetime import UTC, datetime, time
from typing import Any

import pytest

from jobagents.bot.bot import Bot
from jobagents.domain.search import SavedSearch, SearchFilters
from jobagents.graphs.search import SearchOutcome
from jobagents.llm.client import BudgetExceeded
from jobagents.search.prompt import PromptNotUnderstood

CHAT = "42"
STATUS = "✅ Running · database ok"
FILTERS = SearchFilters(query="backend engineer", cities=["pune"])
SAVED = SavedSearch(
    id=7, prompt="backend pune", filters=FILTERS, created_at=datetime(2026, 12, 8, tzinfo=UTC)
)


def outcome() -> SearchOutcome:
    return SearchOutcome(
        search_id=1,
        filters=FILTERS,
        min_fit_score=70,
        found=3,
        new=3,
        kept=1,
        scored=1,
        unscored=0,
        shortlisted=[],
        budget_hit=False,
        errors=[],
    )


class FakeServices:
    def __init__(self) -> None:
        self.find_result: SearchOutcome | Exception = outcome()
        self.prompts: list[str] = []
        self.release: asyncio.Event | None = None
        self.latest: SavedSearch | None = SAVED
        self.saved: list[SavedSearch] = [SAVED]

    async def status_text(self) -> str:
        return STATUS

    async def find(self, prompt: str) -> SearchOutcome:
        self.prompts.append(prompt)
        if self.release is not None:
            await self.release.wait()
        if isinstance(self.find_result, Exception):
            raise self.find_result
        return self.find_result

    async def save_latest(self) -> SavedSearch | None:
        return self.latest

    async def list_saved(self) -> list[SavedSearch]:
        return self.saved

    async def unsave(self, search_id: int) -> bool:
        return search_id == 7

    def saved_search_times(self) -> list[time]:
        return [time(9, 0), time(18, 0)]


def update(chat_id: int, text: str | None) -> dict[str, Any]:
    message: dict[str, Any] = {"message_id": 5, "chat": {"id": chat_id}}
    if text is not None:
        message["text"] = text
    return {"update_id": 1, "message": message}


@pytest.fixture
def services() -> FakeServices:
    return FakeServices()


@pytest.fixture
def bot(fake_telegram, services):
    return Bot(fake_telegram, CHAT, services)


async def say(bot: Bot, text: str) -> None:
    await bot.handle(update(chat_id=42, text=text))
    await bot.wait_idle()


async def test_bot_ignores_other_chats(bot, fake_telegram, services):
    await bot.handle(update(chat_id=999, text="/status"))
    await bot.handle(update(chat_id=999, text="backend jobs in pune"))
    await bot.wait_idle()
    assert fake_telegram.sent == [] and services.prompts == []


async def test_status_reply(bot, fake_telegram):
    await say(bot, "/status")
    assert fake_telegram.sent == [STATUS]


async def test_status_with_the_bot_name_suffix(bot, fake_telegram):
    await say(bot, "/status@job_agents_bot")
    assert fake_telegram.sent == [STATUS]


async def test_start_lists_the_commands(bot, fake_telegram):
    await say(bot, "/start")
    assert all(cmd in fake_telegram.sent[0] for cmd in ("/find", "/save", "/searches", "/status"))


async def test_unknown_command_gets_the_help(bot, fake_telegram, services):
    await say(bot, "/frobnicate")
    assert "/find" in fake_telegram.sent[0] and services.prompts == []


async def test_updates_without_text_are_ignored(bot, fake_telegram):
    await bot.handle(update(chat_id=42, text=None))  # a photo or a sticker
    await bot.handle({"update_id": 2, "edited_message": {"chat": {"id": 42}, "text": "/status"}})
    assert fake_telegram.sent == []


async def test_find_replies_at_once_then_sends_the_results(bot, fake_telegram, services):
    await say(bot, "/find backend Node.js roles in Pune")
    assert services.prompts == ["backend Node.js roles in Pune"]
    assert fake_telegram.sent[0] == "🔎 Searching…"
    assert fake_telegram.sent[1].startswith("🔎 backend engineer · Pune")


async def test_plain_text_is_a_search(bot, fake_telegram, services):
    await say(bot, "java roles in bangalore")
    assert services.prompts == ["java roles in bangalore"] and len(fake_telegram.sent) == 2


async def test_find_without_text_asks_what_to_look_for(bot, fake_telegram, services):
    await say(bot, "/find")
    assert "Tell me what jobs you want" in fake_telegram.sent[0] and services.prompts == []


async def test_greeting_is_not_a_search(bot, fake_telegram, services):
    services.find_result = PromptNotUnderstood("no role")
    await say(bot, "hi")
    assert "Tell me what jobs you want" in fake_telegram.sent[-1]


async def test_second_find_while_busy_is_refused(bot, fake_telegram, services):
    services.release = asyncio.Event()
    await bot.handle(update(chat_id=42, text="backend pune"))
    await bot.handle(update(chat_id=42, text="java bangalore"))
    assert fake_telegram.sent == ["🔎 Searching…", "Still working on your last search."]
    services.release.set()
    await bot.wait_idle()
    assert services.prompts == ["backend pune"] and len(fake_telegram.sent) == 3


async def test_status_still_answers_while_a_search_runs(bot, fake_telegram, services):
    services.release = asyncio.Event()
    await bot.handle(update(chat_id=42, text="backend pune"))
    await bot.handle(update(chat_id=42, text="/status"))
    assert fake_telegram.sent[-1] == STATUS
    services.release.set()
    await bot.wait_idle()


async def test_budget_reached_while_parsing(bot, fake_telegram, services):
    services.find_result = BudgetExceeded("Claude spend this month is $20.01, at the $20.00 cap")
    await say(bot, "backend pune")
    assert "Monthly AI budget reached" in fake_telegram.sent[-1]
    assert "profile.yaml" in fake_telegram.sent[-1]


async def test_other_errors_name_their_type(bot, fake_telegram, services):
    services.find_result = RuntimeError("secret details")
    await say(bot, "backend pune")
    assert fake_telegram.sent[-1] == "Search failed: RuntimeError"


async def test_save_reply_mentions_the_times(bot, fake_telegram):
    await say(bot, "/save")
    assert fake_telegram.sent == [
        "Saved: backend engineer · Pune · last 7 days. It runs at 09:00 and 18:00."
    ]


async def test_save_with_nothing_to_save(bot, fake_telegram, services):
    services.latest = None
    await say(bot, "/save")
    assert fake_telegram.sent == ["Nothing to save yet. Run /find first."]


async def test_searches_lists_the_saved_ones(bot, fake_telegram):
    await say(bot, "/searches")
    assert "#7 backend engineer · Pune" in fake_telegram.sent[0]


@pytest.mark.parametrize(
    ("text", "reply"),
    [
        ("/unsave 7", "Stopped saved search #7."),
        ("/unsave #7", "Stopped saved search #7."),
        ("/unsave 8", "No saved search #8. See /searches."),
        ("/unsave", "Which one? For example: /unsave 7 (see /searches)."),
        ("/unsave abc", "Which one? For example: /unsave 7 (see /searches)."),
    ],
)
async def test_unsave(bot, fake_telegram, text, reply):
    await say(bot, text)
    assert fake_telegram.sent == [reply]


async def test_find_text_on_the_next_line(bot, services):
    await say(bot, "/find\nbackend pune")
    assert services.prompts == ["backend pune"]
