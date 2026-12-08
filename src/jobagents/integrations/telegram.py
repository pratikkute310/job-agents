"""A small Telegram Bot API client (sync httpx): send a message, answer a button tap.

The bot token is part of every API URL, so errors are re-raised as TelegramError with the
URL left out, and httpx's own request log (which prints URLs) is kept quiet.
"""

import logging
from functools import cache
from typing import Any

import httpx

from jobagents.integrations.aws import get_param

TIMEOUT_SECONDS = 10.0

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)


class TelegramError(Exception):
    """A Bot API call failed. The message never contains the token."""


class TelegramClient:
    def __init__(
        self, token: str, chat_id: str, dry_run: bool, http: httpx.Client | None = None
    ) -> None:
        self._base = f"https://api.telegram.org/bot{token}"
        self._chat_id = chat_id
        self._dry_run = dry_run
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)

    def send(self, html: str, reply_markup: dict[str, Any] | None = None) -> None:
        """Send an HTML message to the configured chat. With dry_run, only log it."""
        if self._dry_run:
            logger.info("dry run, not sent:\n%s", html)
            return
        payload: dict[str, Any] = {
            "chat_id": self._chat_id,
            "text": html,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        self._call("sendMessage", payload)

    def answer_callback(self, callback_id: str, text: str) -> None:
        """Show a short notice to the user who tapped a button."""
        if self._dry_run:
            logger.info("dry run, callback %s not answered: %s", callback_id, text)
            return
        self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text})

    def get_updates(self, offset: int | None, timeout: int) -> list[dict[str, Any]]:
        """Wait up to `timeout` seconds for updates (button taps) from `offset` on.

        Used by local runs, which have no public webhook URL. Telegram refuses this call while
        a webhook is set.
        """
        payload = {"timeout": timeout} if offset is None else {"offset": offset, "timeout": timeout}
        result = self._call("getUpdates", payload, wait=timeout + TIMEOUT_SECONDS)
        return list(result or [])

    def _call(self, method: str, payload: dict[str, Any], wait: float = TIMEOUT_SECONDS) -> Any:
        try:
            response = self._http.post(f"{self._base}/{method}", json=payload, timeout=wait)
        except httpx.HTTPError as error:
            raise TelegramError(f"{method} failed: {type(error).__name__}") from None
        if not response.is_success:
            raise TelegramError(f"{method} failed: {response.status_code} {_description(response)}")
        try:
            return response.json().get("result")
        except ValueError:
            return None


@cache
def telegram_client(dry_run: bool, token_param: str, chat_id_param: str) -> TelegramClient:
    """The client for the configured bot and chat, built once per warm container.

    A dry run needs no secrets: it reads nothing from SSM and only logs.
    """
    if dry_run:
        return TelegramClient("", "", dry_run=True)
    return TelegramClient(get_param(token_param), get_param(chat_id_param), dry_run=False)


def _description(response: httpx.Response) -> str:
    try:
        return str(response.json().get("description", ""))
    except ValueError:
        return ""
