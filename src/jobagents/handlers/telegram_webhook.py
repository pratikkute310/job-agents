"""Lambda (Function URL): Telegram calls this when you tap Skip or Watch company on an alert.

Only requests with the webhook secret header (set with setWebhook's secret_token) and taps
from your own chat are accepted; anything else gets 403.
"""

import base64
import hmac
import json
import logging
from datetime import UTC, datetime
from typing import Any

from jobagents.core.settings import Settings
from jobagents.integrations.aws import dynamo_table, get_param
from jobagents.integrations.telegram import TelegramError, telegram_client
from jobagents.storage.alertstore import AlertStore

SECRET_HEADER = "x-telegram-bot-api-secret-token"

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    settings = Settings()
    headers = {name.lower(): value for name, value in (event.get("headers") or {}).items()}
    if not _secret_ok(headers.get(SECRET_HEADER, ""), settings.telegram_secret_param):
        return _response(403)
    try:
        update = json.loads(_body(event))
    except ValueError:
        return _response(400)
    tap = update.get("callback_query") if isinstance(update, dict) else None
    if not isinstance(tap, dict):
        return _response(200)  # a message or other update: nothing to do
    chat_id = str(((tap.get("message") or {}).get("chat") or {}).get("id", ""))
    if chat_id != get_param(settings.telegram_chat_id_param):
        return _response(403)

    store = AlertStore(dynamo_table(settings.state_table))
    action, _, value = str(tap.get("data", "")).partition(":")
    if action == "skip" and value:
        store.record_skip(value, datetime.now(UTC))
        notice = "Skipped"
    elif action == "watch" and value:
        store.add_watch(value)
        notice = f"Watching {value}"
    else:
        notice = "Unknown action"
    logger.info(json.dumps({"tap": action, "value": value}))
    try:
        telegram_client(
            settings.dry_run, settings.telegram_token_param, settings.telegram_chat_id_param
        ).answer_callback(str(tap.get("id", "")), notice)
    except TelegramError:
        # The tap is already saved; only the little notice in Telegram is lost.
        logger.exception("could not answer the button tap")
    return _response(200)


def _secret_ok(given: str, secret_param: str) -> bool:
    if not given or not secret_param:
        return False
    return hmac.compare_digest(given.encode(), get_param(secret_param).encode())


def _body(event: dict[str, Any]) -> str:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body).decode("utf-8")
    return str(body)


def _response(status: int) -> dict[str, Any]:
    return {"statusCode": status, "body": "ok" if status == 200 else "rejected"}
