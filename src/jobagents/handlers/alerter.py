"""Lambda: for each new job (new-jobs queue), alert it now, save it for the digest, or drop it.

A job is claimed in DynamoDB before it is sent or saved, so a redelivered message never alerts
twice. If sending fails the claim is released and the message reported in `batchItemFailures`,
so SQS retries only that one.
"""

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from typing import Any

from jobagents.alerts.fastfilter import FastFilter
from jobagents.alerts.formatting import format_job_alert
from jobagents.core import metrics
from jobagents.core.settings import Settings
from jobagents.domain.models import Job
from jobagents.integrations.aws import dynamo_table, get_param
from jobagents.integrations.telegram import TelegramClient
from jobagents.ml.embeddings import FastEmbedder
from jobagents.storage.alertstore import AlertStore
from jobagents.storage.config import load_profile, load_resumes

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@dataclass(frozen=True)
class _Components:
    filter: FastFilter
    store: AlertStore
    telegram: TelegramClient


def handler(event: dict[str, Any], context: Any) -> dict[str, list[dict[str, str]]]:
    settings = Settings()
    parts = _components(
        settings.config_uri,
        settings.model_dir,
        settings.state_table,
        settings.dry_run,
        settings.telegram_token_param,
        settings.telegram_chat_id_param,
    )
    failures = []
    for record in event.get("Records", []):
        try:
            _process(Job.model_validate_json(record["body"]), parts)
        except Exception:
            logger.exception("alert message failed; SQS will retry it")
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


@cache
def _components(
    config_uri: str,
    model_dir: str,
    state_table: str,
    dry_run: bool,
    token_param: str,
    chat_id_param: str,
) -> _Components:
    """Built once per warm container: loading the model and embedding resumes is the slow part."""
    profile = load_profile(config_uri)
    resumes = load_resumes(config_uri, profile)
    if dry_run:
        telegram = TelegramClient("", "", dry_run=True)  # no secrets needed to only log
    else:
        telegram = TelegramClient(get_param(token_param), get_param(chat_id_param), dry_run=False)
    return _Components(
        filter=FastFilter(profile, resumes, FastEmbedder(model_dir)),
        store=AlertStore(dynamo_table(state_table)),
        telegram=telegram,
    )


def _process(job: Job, parts: _Components) -> None:
    now = datetime.now(UTC)
    decision = parts.filter.decide(job, now)
    logger.info(
        json.dumps(
            {
                "job": job.key,
                "title": job.title,
                "level": decision.level,
                "reason": decision.reason,
                "similarity": round(decision.similarity, 3),
            }
        )
    )
    if decision.level == "drop":
        return
    if not parts.store.claim_alert(job.key_hash, now):
        logger.info(json.dumps({"duplicate": job.key}))
        return
    try:
        if decision.level == "instant":
            text, buttons = format_job_alert(job, decision, now)
            parts.telegram.send(text, buttons)
        else:
            parts.store.add_digest(job, decision, now)
    except Exception:
        parts.store.release_alert(job.key_hash)
        raise
    if decision.level == "instant":
        _emit_delays(job)


def _emit_delays(job: Job) -> None:
    sent_at = datetime.now(UTC)
    metrics.emit("PipelineDelaySeconds", (sent_at - job.first_seen_at).total_seconds())
    # Workday only gives a day ("Posted Today"), which would make this metric meaningless.
    if job.posted_at and job.source != "workday":
        metrics.emit("DetectionDelaySeconds", (job.first_seen_at - job.posted_at).total_seconds())
