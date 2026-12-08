"""Lambda (scheduled at 07:30 and 19:00 IST): send every waiting digest job as one message."""

import logging
from datetime import UTC, datetime
from typing import Any

from jobagents.alerts.formatting import format_digest
from jobagents.core.settings import Settings
from jobagents.integrations.aws import dynamo_table
from jobagents.integrations.telegram import telegram_client
from jobagents.storage.alertstore import AlertStore

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    """Returns how many jobs the digest held (0: nothing was sent)."""
    settings = Settings()
    store = AlertStore(dynamo_table(settings.state_table))
    now = datetime.now(UTC)
    items = store.pop_digest()
    if not items:
        return {"sent": 0}
    client = telegram_client(
        settings.dry_run, settings.telegram_token_param, settings.telegram_chat_id_param
    )
    try:
        client.send(format_digest(items, now))
    except Exception:
        # pop_digest already removed them: put them back for the next digest.
        for job, decision in items:
            store.add_digest(job, decision, now)
        raise
    logger.info('{"digest_sent": %d}', len(items))
    return {"sent": len(items)}
