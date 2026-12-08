"""Lambda: scan the companies named in each scan-queue message; queue the new jobs.

Each SQS message body is `{"company_ids": [...], "tier": "watchlist" | "normal"}`.
A message that fails is reported in `batchItemFailures`, so SQS retries only that one.
"""

import asyncio
import json
import logging
from datetime import UTC, datetime
from functools import cache
from typing import Any

from jobagents.core.settings import Settings
from jobagents.domain.models import Company, Job
from jobagents.domain.profile import Profile
from jobagents.ingestion.scanner import scan_batch
from jobagents.integrations.aws import dynamo_table, sqs_client
from jobagents.storage.config import load_companies, load_profile
from jobagents.storage.snapshot import SnapshotStore

SQS_BATCH_SIZE = 10

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


@cache
def _load_config(config_uri: str) -> tuple[Profile, dict[str, Company]]:
    """Profile and companies by id, read once per warm container."""
    return load_profile(config_uri), {c.id: c for c in load_companies(config_uri)}


def handler(event: dict[str, Any], context: Any) -> dict[str, list[dict[str, str]]]:
    settings = Settings()
    profile, companies_by_id = _load_config(settings.config_uri)
    store = SnapshotStore(dynamo_table(settings.state_table))
    sqs = sqs_client()
    failures = []
    for record in event.get("Records", []):
        try:
            body = json.loads(record["body"])
            companies = _known_companies(body.get("company_ids", []), companies_by_id)
            report = asyncio.run(scan_batch(companies, profile, store, datetime.now(UTC)))
            _queue_jobs(sqs, settings.newjobs_queue_url, report.new_jobs)
            logger.info(
                json.dumps(
                    {
                        "scanned": len(companies),
                        "new": len(report.new_jobs),
                        "errors": report.errors,
                    }
                )
            )
        except Exception:
            logger.exception("scan message failed; SQS will retry it")
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def _known_companies(company_ids: list[str], companies_by_id: dict[str, Company]) -> list[Company]:
    known = []
    for company_id in company_ids:
        if company_id in companies_by_id:
            known.append(companies_by_id[company_id])
        else:
            logger.warning(json.dumps({"unknown_company": company_id}))
    return known


def _queue_jobs(sqs: Any, queue_url: str, jobs: list[Job]) -> None:
    """Send jobs in batches of 10. Jobs SQS refuses are logged in full, then the message fails.

    The snapshot already counts them as seen, so a retry won't find them again: the log line is
    what lets them be recovered (`scripts/forget_job.py` makes a job new again).
    """
    for start in range(0, len(jobs), SQS_BATCH_SIZE):
        chunk = jobs[start : start + SQS_BATCH_SIZE]
        entries = [
            {"Id": str(i), "MessageBody": job.model_dump_json()} for i, job in enumerate(chunk)
        ]
        failed = sqs.send_message_batch(QueueUrl=queue_url, Entries=entries).get("Failed") or []
        if failed:
            unsent = [chunk[int(f["Id"])].model_dump(mode="json") for f in failed]
            logger.error(json.dumps({"unsent_jobs": unsent}))
            raise RuntimeError(f"{len(failed)} new jobs could not be queued")
