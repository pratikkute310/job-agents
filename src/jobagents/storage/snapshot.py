"""Which jobs each company has listed before, so only new ones alert you. Stored in DynamoDB.

Per company, two items:
- `pk=COMPANY#{id}, sk=META`: `list_hash` (sha1 of the sorted job ids) and `day` (when SEEN was
  last written). An unchanged list on the same day costs one read.
- `pk=COMPANY#{id}, sk=SEEN`: `seen`, a map of blake2b(job id) -> the epoch day it was last listed.
  Ids not listed for more than 45 days are forgotten, so a repost after that alerts again.
"""

import hashlib
from dataclasses import dataclass
from datetime import date
from typing import Any

MEMORY_DAYS = 45
FORGOTTEN = "forgotten"
_EPOCH = date(1970, 1, 1)


@dataclass(frozen=True)
class SnapshotResult:
    new_ids: list[str]
    # True on a company's first scan: its existing jobs are remembered, not alerted.
    baseline: bool


class SnapshotStore:
    def __init__(self, table: Any) -> None:
        self._table = table

    def record(self, company_id: str, job_ids: list[str], today: date) -> SnapshotResult:
        """Remember the jobs listed today and return the ones not seen in the last 45 days."""
        ids = list(dict.fromkeys(job_ids))
        pk = _pk(company_id)
        list_hash = hashlib.sha1("\n".join(sorted(ids)).encode()).hexdigest()
        day = (today - _EPOCH).days

        meta = self._table.get_item(Key={"pk": pk, "sk": "META"}).get("Item")
        if meta is None:
            self._write(pk, {_key(i): day for i in ids}, list_hash, day)
            return SnapshotResult(new_ids=[], baseline=True)
        # Same list, already refreshed today: nothing new and nothing to update.
        if meta.get("list_hash") == list_hash and int(meta.get("day", -1)) == day:
            return SnapshotResult(new_ids=[], baseline=False)

        item = self._table.get_item(Key={"pk": pk, "sk": "SEEN"}).get("Item") or {}
        seen = {
            key: int(last)
            for key, last in (item.get("seen") or {}).items()
            if day - int(last) <= MEMORY_DAYS
        }
        new_ids = [i for i in ids if _key(i) not in seen]
        seen.update({_key(i): day for i in ids})
        self._write(pk, seen, list_hash, day)
        return SnapshotResult(new_ids=new_ids, baseline=False)

    def forget(self, company_id: str, job_id: str) -> None:
        """Make one job count as new on the next scan (for testing alerts end to end)."""
        pk = _pk(company_id)
        self._table.update_item(
            Key={"pk": pk, "sk": "SEEN"},
            UpdateExpression="REMOVE seen.#k",
            ExpressionAttributeNames={"#k": _key(job_id)},
        )
        self._table.update_item(
            Key={"pk": pk, "sk": "META"},
            UpdateExpression="SET list_hash = :h",
            ExpressionAttributeValues={":h": FORGOTTEN},
        )

    def _write(self, pk: str, seen: dict[str, int], list_hash: str, day: int) -> None:
        # SEEN first: if the META write fails, the next scan simply re-reads SEEN.
        self._table.put_item(Item={"pk": pk, "sk": "SEEN", "seen": seen})
        self._table.put_item(Item={"pk": pk, "sk": "META", "list_hash": list_hash, "day": day})


def _pk(company_id: str) -> str:
    return f"COMPANY#{company_id}"


def _key(job_id: str) -> str:
    return hashlib.blake2b(job_id.encode(), digest_size=8).hexdigest()
