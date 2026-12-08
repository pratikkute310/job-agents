"""Telegram message text (HTML parse mode) for instant alerts and the digest."""

from datetime import datetime
from html import escape
from typing import Any

from jobagents.domain.location import MULTIPLE, REMOTE_INDIA
from jobagents.domain.models import AlertDecision, Job

DIGEST_LINES = 20
_CITY_LABELS = {REMOTE_INDIA: "Remote (India)", MULTIPLE: "Multiple locations"}


def format_job_alert(
    job: Job, decision: AlertDecision, now: datetime
) -> tuple[str, dict[str, Any]]:
    """The alert text and its buttons: Open, Skip, Watch company."""
    lines = [
        f"🆕 <b>{escape(job.title)}</b>",
        f"{escape(job.company_name)} · {_city_label(job.city)}",
        f"posted {_age(now - job.posted_at)}" if job.posted_at else "found just now",
    ]
    if decision.best_resume:
        lines.append(f"resume: {escape(decision.best_resume)} · match {decision.similarity:.0%}")
    # callback_data is capped at 64 bytes: a 16-char hash and a <= 50-char company id both fit.
    keyboard = {
        "inline_keyboard": [
            [{"text": "Open", "url": job.url}],
            [
                {"text": "Skip", "callback_data": f"skip:{job.key_hash}"},
                {"text": "Watch company", "callback_data": f"watch:{job.company_id}"},
            ],
        ]
    }
    return "\n".join(lines), keyboard


def format_digest(items: list[tuple[Job, AlertDecision]], now: datetime) -> str:
    """One message: a header, the first 20 jobs as links (best first), then how many more."""
    lines = [f"📋 <b>Digest · {now.day} {now:%b}</b> — {len(items)} jobs"]
    for job, decision in items[:DIGEST_LINES]:
        lines.append(
            f'• <a href="{escape(job.url, quote=True)}">{escape(job.title)}</a>'
            f" — {escape(job.company_name)}, {_city_label(job.city)} ({decision.similarity:.0%})"
        )
    if len(items) > DIGEST_LINES:
        lines.append(f"…and {len(items) - DIGEST_LINES} more")
    return "\n".join(lines)


def _city_label(city: str) -> str:
    return _CITY_LABELS.get(city) or escape(city.title())


def _age(delta: Any) -> str:
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 3600:
        return f"{max(1, seconds // 60)} min ago"
    if seconds < 86400:
        return f"{seconds // 3600} h ago"
    days = seconds // 86400
    return f"{days} day ago" if days == 1 else f"{days} days ago"
