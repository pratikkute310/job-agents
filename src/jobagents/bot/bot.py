"""Turns Telegram updates into replies. Only the configured chat is ever answered."""

from typing import Any, Protocol

from jobagents.bot.formatting import HELP_TEXT
from jobagents.integrations.telegram import TelegramClient


class BotServices(Protocol):
    """What the bot can ask the rest of the app for."""

    async def status_text(self) -> str: ...


class Bot:
    def __init__(self, telegram: TelegramClient, chat_id: str, services: BotServices) -> None:
        self._telegram = telegram
        self._chat_id = chat_id
        self._services = services

    async def handle(self, update: dict[str, Any]) -> None:
        """Reply to a text message from the configured chat; ignore everything else."""
        message = update.get("message")
        if not isinstance(message, dict) or not self._is_ours(message):
            return
        text = message.get("text")
        if not isinstance(text, str):
            return
        if _command(text) == "/status":
            await self._telegram.send(await self._services.status_text())
        else:
            await self._telegram.send(HELP_TEXT)

    def _is_ours(self, message: dict[str, Any]) -> bool:
        chat = message.get("chat")
        return isinstance(chat, dict) and str(chat.get("id")) == self._chat_id


def _command(text: str) -> str:
    """`/status@job_agents_bot now` -> `/status`; plain text -> its first word."""
    words = text.split(maxsplit=1)
    return words[0].split("@", 1)[0].lower() if words else ""
