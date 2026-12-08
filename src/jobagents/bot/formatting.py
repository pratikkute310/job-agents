"""Message text for the bot. Messages are Telegram HTML: escape anything that isn't ours."""

import html
import re
from datetime import time

from jobagents.domain.location import MULTIPLE, REMOTE_INDIA
from jobagents.domain.search import SavedSearch
from jobagents.graphs.search import ScoredJob, SearchOutcome

# Telegram's limit is 4096 characters; stay clear of it.
MAX_SAFE_CHARS = 4000
MAX_ERROR_LINES = 5
MAX_ERROR_CHARS = 300
MAX_TITLE_CHARS = 200

HELP_TEXT = (
    "<b>Job Agents</b>\n"
    "\n"
    "Type what you're looking for, e.g. <i>backend Node.js roles in Pune, 3–5 years</i>\n"
    "\n"
    "/find &lt;what&gt;: search now and score the new jobs\n"
    "/save: rerun your last search every day\n"
    "/searches: list saved searches\n"
    "/unsave &lt;id&gt;: stop a saved search\n"
    "/status: database, jobs found and AI spend this month\n"
    "/start: show this help"
)
ASK_FOR_PROMPT = (
    "Tell me what jobs you want, for example: backend Node.js roles in Pune, 3–5 years."
)
SEARCHING = "🔎 Searching…"
BUDGET_REACHED = (
    "Monthly AI budget reached ({detail}). Raise llm_monthly_budget_usd in profile.yaml or "
    "wait for next month."
)
BUSY = "Still working on your last search."


def city_label(city: str) -> str:
    if city == REMOTE_INDIA:
        return "Remote (India)"
    if city == MULTIPLE:
        return "Multiple locations"
    return city.title()


def format_results(outcome: SearchOutcome, limit: int = 10) -> str:
    """The shortlist, best first, cut to fit one Telegram message."""
    head = [
        f"🔎 {html.escape(outcome.filters.describe())}",
        f"Found {outcome.found} · new {outcome.new} · good fit {len(outcome.shortlisted)}",
        "",
    ]
    notes = []
    if outcome.budget_hit:
        notes.append(f"⚠️ Monthly AI budget reached: {outcome.unscored} jobs weren't scored.")
    notes += [
        f"⚠️ {html.escape(error[:MAX_ERROR_CHARS])}" for error in outcome.errors[:MAX_ERROR_LINES]
    ]
    if not outcome.shortlisted:
        body = [f"No new jobs above fit {outcome.min_fit_score} this time."]
        return "\n".join(head + body + ([""] + notes if notes else []))

    blocks = [_job_block(i, job) for i, job in enumerate(outcome.shortlisted[:limit], 1)]
    while True:
        hidden = len(outcome.shortlisted) - len(blocks)
        more = [f"…and {hidden} more"] if hidden else []
        text = "\n".join(head + blocks + more + ([""] + notes if notes else []))
        if len(text) <= MAX_SAFE_CHARS or len(blocks) <= 1:
            return text
        blocks.pop()


def format_saved(searches: list[SavedSearch]) -> str:
    if not searches:
        return "No saved searches. Run /find, then /save to rerun it every day."
    lines = ["<b>Saved searches</b>"]
    lines += [
        f"{i}. #{search.id} {html.escape(search.filters.describe())}"
        for i, search in enumerate(searches, 1)
    ]
    lines += ["", "Stop one with /unsave &lt;id&gt;"]
    return "\n".join(lines)


def format_status(counts: dict[str, int], spent_usd: float, budget_usd: float, saved: int) -> str:
    return "\n".join(
        [
            "✅ Running · database ok",
            f"Jobs stored: {sum(counts.values())} · good fit: {counts.get('shortlisted', 0)}",
            f"AI spend this month: ${spent_usd:.2f} of ${budget_usd:.2f}",
            f"Saved searches: {saved}",
        ]
    )


def format_times(times: list[time]) -> str:
    """[09:00, 18:00] -> "09:00 and 18:00"."""
    labels = [moment.strftime("%H:%M") for moment in times]
    return (
        " and ".join([", ".join(labels[:-1]), labels[-1]]) if len(labels) > 1 else "".join(labels)
    )


_LINK = re.compile(r'<a href="([^"]*)">(.*?)</a>', re.DOTALL)
_TAG = re.compile(r"<[^>]+>")


def plain_text(message: str) -> str:
    """A bot message for a terminal: links become "title (url)", other tags go."""
    message = _LINK.sub(lambda m: f"{m.group(2)} ({m.group(1)})", message)
    return html.unescape(_TAG.sub("", message))


def _job_block(number: int, scored: ScoredJob) -> str:
    job, score = scored.job, scored.score
    link = html.escape(job.apply_url or job.url)
    line = (
        f'{number}. <a href="{link}">{html.escape(job.title[:MAX_TITLE_CHARS])}</a> — '
        f"{html.escape(job.company)}, {html.escape(city_label(job.city))} · fit {score.score}"
    )
    if score.keywords_total:
        line += f" · {score.keywords_hit}/{score.keywords_total}"
    if score.reasons:
        line += f"\n   {html.escape('; '.join(score.reasons))}"
    return line
