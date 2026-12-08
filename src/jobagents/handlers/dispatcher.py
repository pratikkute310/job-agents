"""Lambda, run on a schedule per tier: put one scan-queue message per batch of 25 companies.

Event: `{"tier": "watchlist" | "normal"}` (watchlist every 3 minutes, normal every 30).
"""

import json
import logging
from typing import Any

from jobagents.core.settings import Settings
from jobagents.ingestion.dispatch import batch_ids, select_companies
from jobagents.integrations.aws import dynamo_table, sqs_client
from jobagents.storage.alertstore import AlertStore
from jobagents.storage.config import load_companies

TIERS = ("watchlist", "normal")

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    tier = event.get("tier")
    if tier not in TIERS:
        raise ValueError(f"tier must be one of {TIERS}, got {tier!r}")
    settings = Settings()
    try:
        companies = load_companies(settings.config_uri)
    except FileNotFoundError:
        # A fresh stack before you upload your config: nothing to scan yet, not an error.
        logger.warning(json.dumps({"config missing": settings.config_uri}))
        return {"batches": 0}

    overrides = AlertStore(dynamo_table(settings.state_table)).watch_overrides()
    batches = batch_ids(select_companies(companies, tier, overrides))
    sqs = sqs_client()
    for ids in batches:
        sqs.send_message(
            QueueUrl=settings.scan_queue_url,
            MessageBody=json.dumps({"company_ids": ids, "tier": tier}),
        )
    logger.info(json.dumps({"tier": tier, "batches": len(batches)}))
    return {"batches": len(batches)}
