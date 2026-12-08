"""A small async Telegram Bot API client: send a message, answer a button tap, poll for updates.

The bot token is part of every API URL, so errors are re-raised as TelegramError with the
URL left out, and httpx's own request log (which prints URLs) is kept quiet.
"""

import logging
from typing import Any

import httpx

TIMEOUT_SECONDS = 10.0
MAX_MESSAGE_CHARS = 4096

logging.getLogger("httpx").setLevel(logging.WARNING)


class TelegramError(Exception):
    """A Bot API call failed. The message never contains the token."""


class TelegramClient:
    def __init__(self, token: str, chat_id: str, http: httpx.AsyncClient | None = None) -> None:
        self._base = f"https://api.telegram.org/bot{token}"
        self._chat_id = chat_id
        self._owns_http = http is None
        self._http = http or httpx.AsyncClient(timeout=TIMEOUT_SECONDS)

    async def send(self, html: str, reply_markup: dict[str, Any] | None = None) -> int:
        """Send an HTML message to the configured chat; returns its message id."""
        payload: dict[str, Any] = {
            "chat_id": self._chat_id,
            "text": html,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        result = await self._call("sendMessage", payload)
        message_id = result.get("message_id") if isinstance(result, dict) else None
        if not isinstance(message_id, int):
            raise TelegramError("sendMessage failed: the reply has no message id")
        return message_id

    async def answer_callback(self, callback_id: str, text: str) -> None:
        """Show a short notice to the user who tapped a button."""
        await self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})

    async def get_updates(
        self,
        offset: int | None,
        timeout: int,  # noqa: ASYNC109 - Telegram's long-poll length, not a cancel timeout
    ) -> list[dict[str, Any]]:
        """Wait up to `timeout` seconds for messages and taps from `offset` on.

        A PC has no public webhook address, so the bot long-polls. Telegram refuses this call
        while a webhook is set.
        """
        payload = {"timeout": timeout} if offset is None else {"offset": offset, "timeout": timeout}
        result = await self._call("getUpdates", payload, wait=timeout + TIMEOUT_SECONDS)
        if not isinstance(result, list):
            return []
        return [update for update in result if isinstance(update, dict)]

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def _call(
        self, method: str, payload: dict[str, Any], wait: float = TIMEOUT_SECONDS
    ) -> Any:
        try:
            response = await self._http.post(f"{self._base}/{method}", json=payload, timeout=wait)
        except httpx.HTTPError as error:
            raise TelegramError(f"{method} failed: {type(error).__name__}") from None
        if not response.is_success:
            raise TelegramError(f"{method} failed: {response.status_code} {_description(response)}")
        try:
            return response.json().get("result")
        except ValueError:
            return None


def _description(response: httpx.Response) -> str:
    try:
        return str(response.json().get("description", ""))
    except ValueError:
        return ""
