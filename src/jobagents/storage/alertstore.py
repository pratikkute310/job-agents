"""Alert bookkeeping in DynamoDB: send each job once, the digest list, Watch and Skip taps.

Items (all expire through the table's TTL attribute `expires_at`, epoch seconds):
- `ALERT#{hash}/ALERT`: this job was alerted (45 days), so a redelivered message can't alert twice.
- `DIGEST/{iso time}#{hash}`: a job waiting for the next digest (3 days).
- `CONFIG/WATCH`: string set `ids` of companies you tapped Watch on (no expiry).
- `SKIP#{hash}/SKIP`: a job you tapped Skip on (365 days), kept for later tuning.
"""

from datetime import datetime, timedelta
from typing import Any

from botocore.exceptions import ClientError

from jobagents.domain.models import AlertDecision, Job

ALERT_DAYS = 45
DIGEST_DAYS = 3
SKIP_DAYS = 365


class AlertStore:
    def __init__(self, table: Any) -> None:
        self._table = table

    def claim_alert(self, job_hash: str, now: datetime) -> bool:
        """True if this job hasn't been alerted yet (and marks it as alerted); False otherwise."""
        try:
            self._table.put_item(
                Item={
                    "pk": f"ALERT#{job_hash}",
                    "sk": "ALERT",
                    "expires_at": _ttl(now, ALERT_DAYS),
                },
                # TTL deletion can lag by a day or two, so an expired claim also counts as free.
                ConditionExpression="attribute_not_exists(pk) OR expires_at < :now",
                ExpressionAttributeValues={":now": int(now.timestamp())},
            )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def release_alert(self, job_hash: str) -> None:
        """Undo a claim, e.g. when sending the alert failed, so a retry can send it."""
        self._table.delete_item(Key={"pk": f"ALERT#{job_hash}", "sk": "ALERT"})

    def add_digest(self, job: Job, decision: AlertDecision, now: datetime) -> None:
        self._table.put_item(
            Item={
                "pk": "DIGEST",
                "sk": f"{now.isoformat()}#{job.key_hash}",
                "job": job.model_dump_json(),
                "decision": decision.model_dump_json(),
                "expires_at": _ttl(now, DIGEST_DAYS),
            }
        )

    def pop_digest(self) -> list[tuple[Job, AlertDecision]]:
        """Every waiting digest item, best match first. They are removed from the table."""
        items: list[dict[str, Any]] = []
        query: dict[str, Any] = {
            "KeyConditionExpression": "pk = :pk",
            "ExpressionAttributeValues": {":pk": "DIGEST"},
        }
        while True:
            page = self._table.query(**query)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                break
            query["ExclusiveStartKey"] = page["LastEvaluatedKey"]
        with self._table.batch_writer() as batch:
            for item in items:
                batch.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
        entries = [
            (
                Job.model_validate_json(item["job"]),
                AlertDecision.model_validate_json(item["decision"]),
            )
            for item in items
        ]
        return sorted(entries, key=lambda entry: entry[1].similarity, reverse=True)

    def add_watch(self, company_id: str) -> None:
        self._table.update_item(
            Key={"pk": "CONFIG", "sk": "WATCH"},
            UpdateExpression="ADD ids :id",
            ExpressionAttributeValues={":id": {company_id}},
        )

    def watch_overrides(self) -> set[str]:
        """Companies you tapped Watch on: scanned with the watchlist tier from then on."""
        item = self._table.get_item(Key={"pk": "CONFIG", "sk": "WATCH"}).get("Item") or {}
        return set(item.get("ids", set()))

    def record_skip(self, job_hash: str, now: datetime) -> None:
        self._table.put_item(
            Item={"pk": f"SKIP#{job_hash}", "sk": "SKIP", "expires_at": _ttl(now, SKIP_DAYS)}
        )


def _ttl(now: datetime, days: int) -> int:
    return int((now + timedelta(days=days)).timestamp())
