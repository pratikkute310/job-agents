"""Turns Telegram updates into replies. Only the configured chat is ever answered.

A search takes a minute or two, so it runs in a background task: the bot replies at once
and keeps answering other commands meanwhile. One search runs at a time.
"""

import asyncio
import contextlib
import html
import logging
from datetime import time
from typing import Any, Protocol

from jobagents.bot.formatting import (
    ASK_FOR_PROMPT,
    BUDGET_REACHED,
    BUSY,
    HELP_TEXT,
    SEARCHING,
    format_results,
    format_saved,
    format_times,
)
from jobagents.domain.search import SavedSearch
from jobagents.graphs.search import SearchOutcome
from jobagents.integrations.telegram import TelegramClient
from jobagents.llm.client import BudgetExceeded
from jobagents.search.prompt import PromptNotUnderstood

UNSAVE_USAGE = "Which one? For example: /unsave 7 (see /searches)."

logger = logging.getLogger(__name__)


class BotServices(Protocol):
    """What the bot can ask the rest of the app for."""

    async def status_text(self) -> str: ...

    async def find(self, prompt: str) -> SearchOutcome: ...

    async def save_latest(self) -> SavedSearch | None: ...

    async def list_saved(self) -> list[SavedSearch]: ...

    async def unsave(self, search_id: int) -> bool: ...

    def saved_search_times(self) -> list[time]: ...


class Bot:
    def __init__(self, telegram: TelegramClient, chat_id: str, services: BotServices) -> None:
        self._telegram = telegram
        self._chat_id = chat_id
        self._services = services
        self._search: asyncio.Task[None] | None = None

    async def handle(self, update: dict[str, Any]) -> None:
        """Reply to a text message from the configured chat; ignore everything else."""
        message = update.get("message")
        if not isinstance(message, dict) or not self._is_ours(message):
            return
        text = message.get("text")
        if not isinstance(text, str):
            return
        command, rest = _split(text)
        if command == "/status":
            await self._telegram.send(await self._services.status_text())
        elif command == "/find":
            await self._start_search(rest)
        elif command == "/save":
            await self._telegram.send(await self._save())
        elif command == "/searches":
            await self._telegram.send(format_saved(await self._services.list_saved()))
        elif command == "/unsave":
            await self._telegram.send(await self._unsave(rest))
        elif command.startswith("/"):
            await self._telegram.send(HELP_TEXT)
        else:
            await self._start_search(text.strip())

    async def wait_idle(self) -> None:
        """Wait for the running search, if any, to finish and reply."""
        if self._search is not None:
            await asyncio.gather(self._search, return_exceptions=True)

    async def aclose(self) -> None:
        """Stop a running search (on shutdown)."""
        if self._search is not None and not self._search.done():
            self._search.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._search

    async def _start_search(self, prompt: str) -> None:
        if not prompt:
            await self._telegram.send(ASK_FOR_PROMPT)
            return
        if self._search is not None and not self._search.done():
            await self._telegram.send(BUSY)
            return
        await self._telegram.send(SEARCHING)
        self._search = asyncio.create_task(self._search_and_reply(prompt))

    async def _search_and_reply(self, prompt: str) -> None:
        try:
            reply = format_results(await self._services.find(prompt))
        except PromptNotUnderstood:
            reply = ASK_FOR_PROMPT
        except BudgetExceeded as error:
            reply = BUDGET_REACHED.format(detail=html.escape(str(error)))
        except Exception as error:  # the bot must survive any failure; details go to the log
            logger.exception("search failed")
            reply = f"Search failed: {type(error).__name__}"
        try:
            await self._telegram.send(reply)
        except Exception:
            logger.exception("couldn't send the search results")

    async def _save(self) -> str:
        saved = await self._services.save_latest()
        if saved is None:
            return "Nothing to save yet. Run /find first."
        times = format_times(self._services.saved_search_times())
        return f"Saved: {html.escape(saved.filters.describe())}. It runs at {times}."

    async def _unsave(self, argument: str) -> str:
        number = argument.strip().lstrip("#")
        if not number.isdigit():
            return UNSAVE_USAGE
        if await self._services.unsave(int(number)):
            return f"Stopped saved search #{number}."
        return f"No saved search #{number}. See /searches."

    def _is_ours(self, message: dict[str, Any]) -> bool:
        chat = message.get("chat")
        return isinstance(chat, dict) and str(chat.get("id")) == self._chat_id


def _split(text: str) -> tuple[str, str]:
    """`/find@job_agents_bot node pune` -> ("/find", "node pune"); plain text -> ("", "")."""
    stripped = text.strip()
    if not stripped.startswith("/"):
        return "", ""
    first, *rest = stripped.split(maxsplit=1)  # any whitespace, newlines included
    return first.split("@", 1)[0].lower(), rest[0].strip() if rest else ""
