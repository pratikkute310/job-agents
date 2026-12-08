"""Run the whole alert pipeline on this laptop: the real Lambda handlers, with AWS faked in memory.

    uv run python scripts/run_local.py               # scan forever, alerts to your Telegram
    uv run python scripts/run_local.py --test-alert  # send one sample alert and stop
    uv run python scripts/run_local.py --once        # scan every company once and stop
    uv run python scripts/run_local.py --dry-run     # print alerts here instead of sending them

AWS (DynamoDB, SQS, SSM) is simulated with moto, so no AWS account is used, and fake credentials
make sure nothing can reach a real one. The state table is saved to `local_cache/state.json`
after every round, so a restart doesn't start from a silent baseline again.

The Telegram token and chat id come from `.env` (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID) and go
only into the simulated SSM. Button taps are fetched with getUpdates, since a laptop has no
public webhook URL. moto is a dev dependency: this module is never imported by the Lambdas.
"""

import argparse
import json
import logging
import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from datetime import time as clock
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import boto3

from jobagents.alerts.formatting import format_job_alert
from jobagents.domain.models import AlertDecision, Job
from jobagents.handlers import alerter, digest, dispatcher, scanner, telegram_webhook
from jobagents.integrations.telegram import TelegramClient, TelegramError, telegram_client
from jobagents.storage.config import load_profile

STATE_TABLE = "jobagents-local-state"
TOKEN_PARAM = "/local/telegram/token"
CHAT_ID_PARAM = "/local/telegram/chat_id"
SECRET_PARAM = "/local/telegram/webhook_secret"
WATCHLIST_EVERY = timedelta(minutes=3)
NORMAL_EVERY = timedelta(minutes=30)
DIGEST_TIMES = (clock(7, 30), clock(19, 0))
LONG_POLL_SECONDS = 50
# Every environment variable main() sets (tests restore them afterwards).
MANAGED_ENV = (
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
    "AWS_DEFAULT_REGION",
    "JA_ENV",
    "JA_CONFIG_URI",
    "JA_MODEL_DIR",
    "JA_DRY_RUN",
    "JA_STATE_TABLE",
    "JA_SCAN_QUEUE_URL",
    "JA_NEWJOBS_QUEUE_URL",
    "JA_TELEGRAM_TOKEN_PARAM",
    "JA_TELEGRAM_CHAT_ID_PARAM",
    "JA_TELEGRAM_SECRET_PARAM",
)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

Handler = Any  # a Lambda handler: (event, context) -> {"batchItemFailures": [...]}


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines of a .env file; comments, blank lines and other lines are skipped."""
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'").strip()
    return values


def next_digest_time(now: datetime, timezone: str) -> datetime:
    """The first digest time (07:30 or 19:00 in `timezone`) strictly after `now`, in UTC."""
    local = now.astimezone(ZoneInfo(timezone))
    for days in (0, 1):
        day = local.date() + timedelta(days=days)
        for at in DIGEST_TIMES:
            candidate = datetime.combine(day, at, tzinfo=local.tzinfo)
            if candidate > local:
                return candidate.astimezone(UTC)
    raise AssertionError("unreachable: there is always a digest within a day")


def create_fake_aws(token: str, chat_id: str, webhook_secret: str) -> None:
    """Inside an active moto mock: create the table, queues and secrets the handlers expect."""
    dynamodb = boto3.client("dynamodb")
    dynamodb.create_table(
        TableName=STATE_TABLE,
        KeySchema=[
            {"AttributeName": "pk", "KeyType": "HASH"},
            {"AttributeName": "sk", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "pk", "AttributeType": "S"},
            {"AttributeName": "sk", "AttributeType": "S"},
        ],
        ProvisionedThroughput={"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
    )
    sqs = boto3.client("sqs")
    os.environ["JA_SCAN_QUEUE_URL"] = sqs.create_queue(QueueName="scan")["QueueUrl"]
    os.environ["JA_NEWJOBS_QUEUE_URL"] = sqs.create_queue(QueueName="newjobs")["QueueUrl"]
    ssm = boto3.client("ssm")
    for name, value in (
        (TOKEN_PARAM, token),
        (CHAT_ID_PARAM, chat_id),
        (SECRET_PARAM, webhook_secret),
    ):
        if value:
            ssm.put_parameter(Name=name, Value=value, Type="SecureString")
    os.environ.update(
        {
            "JA_STATE_TABLE": STATE_TABLE,
            "JA_TELEGRAM_TOKEN_PARAM": TOKEN_PARAM,
            "JA_TELEGRAM_CHAT_ID_PARAM": CHAT_ID_PARAM,
            "JA_TELEGRAM_SECRET_PARAM": SECRET_PARAM,
        }
    )


class LocalRunner:
    """Calls the Lambda handlers the way AWS would: schedule, then drain each queue."""

    def __init__(
        self, telegram: TelegramClient | None, webhook_secret: str, state_file: Path | None
    ) -> None:
        self._telegram = telegram
        self._secret = webhook_secret
        self._state_file = state_file
        self._offset: int | None = None
        self._sqs = boto3.client("sqs")
        self._dynamodb = boto3.client("dynamodb")

    @property
    def sends_to_telegram(self) -> bool:
        return self._telegram is not None

    def scan(self, tier: str) -> None:
        """One scheduled tick: dispatch the tier, scan its companies, decide every new job."""
        batches = dispatcher.handler({"tier": tier}, None)["batches"]
        logger.info("%s scan: %d batch(es) of companies", tier, batches)
        self._drain(os.environ["JA_SCAN_QUEUE_URL"], scanner.handler)
        self._drain(os.environ["JA_NEWJOBS_QUEUE_URL"], alerter.handler)

    def send_digest(self) -> int:
        sent: int = digest.handler({}, None)["sent"]
        logger.info("digest: %d job(s)", sent)
        return sent

    def handle_taps(self, timeout: int) -> int:
        """Wait up to `timeout` seconds for Skip / Watch taps; each goes to the webhook handler."""
        if self._telegram is None:
            return 0
        taps = 0
        for update in self._telegram.get_updates(self._offset, timeout):
            self._offset = int(update["update_id"]) + 1
            event = {
                "headers": {telegram_webhook.SECRET_HEADER: self._secret},
                "body": json.dumps(update),
                "isBase64Encoded": False,
            }
            telegram_webhook.handler(event, None)
            taps += "callback_query" in update
        return taps

    def send_test_alert(self) -> None:
        """One made-up alert, with working buttons, to check the bot reaches your phone."""
        now = datetime.now(UTC)
        job = Job(
            external_id="test",
            title="Test alert: Job Agents can reach you",
            location_text="Pune, India",
            url="https://github.com/pratikkute310/job-agents",
            posted_at=None,
            company_id="test",
            company_name="Job Agents",
            source="greenhouse",
            city="pune",
            first_seen_at=now,
        )
        decision = AlertDecision(level="instant", reason="test", similarity=1.0, best_resume=None)
        text, buttons = format_job_alert(job, decision, now)
        if self._telegram is None:
            logger.info("dry run, not sent:\n%s", text)
            return
        self._telegram.send(text, buttons)

    def save_state(self) -> int:
        """Write every item of the state table to the state file. Returns the item count."""
        if self._state_file is None:
            return 0
        items: list[dict[str, Any]] = []
        for page in self._dynamodb.get_paginator("scan").paginate(TableName=STATE_TABLE):
            items.extend(page["Items"])
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        partial = self._state_file.with_suffix(".tmp")
        partial.write_text(json.dumps(items), encoding="utf-8")
        partial.replace(self._state_file)  # a crash mid-write never leaves a broken file
        return len(items)

    def load_state(self) -> int:
        """Put the saved items back into the (empty) state table. Returns the item count."""
        if self._state_file is None or not self._state_file.exists():
            return 0
        items = json.loads(self._state_file.read_text(encoding="utf-8"))
        for item in items:
            self._dynamodb.put_item(TableName=STATE_TABLE, Item=item)
        return len(items)

    def _drain(self, queue_url: str, handler: Handler) -> None:
        """Feed queued messages to a handler, 10 at a time, deleting the ones it handled.

        Failed messages stay hidden for 30 seconds (the visibility timeout), so this ends; they are
        retried on a later round, as SQS would.
        """
        while True:
            messages = self._sqs.receive_message(
                QueueUrl=queue_url, MaxNumberOfMessages=10, WaitTimeSeconds=0
            ).get("Messages", [])
            if not messages:
                return
            records = [{"messageId": m["MessageId"], "body": m["Body"]} for m in messages]
            result = handler({"Records": records}, None)
            failed = {f["itemIdentifier"] for f in result["batchItemFailures"]}
            for message in messages:
                if message["MessageId"] not in failed:
                    self._sqs.delete_message(
                        QueueUrl=queue_url, ReceiptHandle=message["ReceiptHandle"]
                    )


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    env = read_env_file(Path(args.env_file))
    token, chat_id = env.get("TELEGRAM_BOT_TOKEN", ""), env.get("TELEGRAM_CHAT_ID", "")
    dry_run = args.dry_run or not (token and chat_id)
    if dry_run and not args.dry_run:
        logger.warning(
            "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is empty in %s: alerts are printed here",
            args.env_file,
        )
    _use_simulated_aws(args, dry_run)

    from moto import mock_aws  # dev dependency, only needed here

    with mock_aws():
        secret = secrets.token_urlsafe(32)
        create_fake_aws("" if dry_run else token, "" if dry_run else chat_id, secret)
        client = None if dry_run else telegram_client(False, TOKEN_PARAM, CHAT_ID_PARAM)
        runner = LocalRunner(client, secret, Path(args.state_file))
        if args.test_alert:
            runner.send_test_alert()
            logger.info("test alert %s", "printed above" if dry_run else "sent: check Telegram")
            return 0
        logger.info("loaded %d saved item(s) from %s", runner.load_state(), args.state_file)
        if args.once:
            _run_round(runner, ("normal", "watchlist"))
            return 0
        _run_forever(runner, load_profile(args.config).timezone)
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Job Agents on this laptop (AWS simulated).")
    parser.add_argument("--config", default="config/local", help="folder with profile.yaml etc.")
    parser.add_argument(
        "--env-file", default=".env", help="file with the Telegram token and chat id"
    )
    parser.add_argument("--state-file", default="local_cache/state.json")
    parser.add_argument("--model-dir", default=".models", help="where the embedding model is kept")
    parser.add_argument("--dry-run", action="store_true", help="print alerts instead of sending")
    parser.add_argument("--once", action="store_true", help="scan every company once, then stop")
    parser.add_argument(
        "--test-alert", action="store_true", help="send one sample alert, then stop"
    )
    return parser.parse_args(argv)


def _use_simulated_aws(args: argparse.Namespace, dry_run: bool) -> None:
    """Fake credentials first, so even a bug could never reach a real AWS account."""
    for name in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
        os.environ.pop(name, None)
    os.environ.update(
        {
            "AWS_ACCESS_KEY_ID": "local",
            "AWS_SECRET_ACCESS_KEY": "local",
            "AWS_SESSION_TOKEN": "local",
            "AWS_DEFAULT_REGION": "ap-south-1",
            "JA_ENV": "local",
            "JA_CONFIG_URI": args.config,
            "JA_MODEL_DIR": args.model_dir,
            "JA_DRY_RUN": "true" if dry_run else "false",
        }
    )


def _run_round(runner: LocalRunner, tiers: tuple[str, ...]) -> None:
    for tier in tiers:
        try:
            runner.scan(tier)
        except Exception:
            logger.exception("%s scan failed; trying again next round", tier)
    runner.save_state()


def _run_forever(runner: LocalRunner, timezone: str) -> None:
    """Watchlist every 3 minutes, the rest every 30, digests at 07:30 and 19:00. Ctrl+C stops."""
    now = datetime.now(UTC)
    next_watchlist = next_normal = now
    next_digest = next_digest_time(now, timezone)
    logger.info("running: press Ctrl+C to stop")
    try:
        while True:
            now = datetime.now(UTC)
            tiers = []
            if now >= next_normal:
                tiers.append("normal")
                next_normal = now + NORMAL_EVERY
            if now >= next_watchlist:
                tiers.append("watchlist")
                next_watchlist = now + WATCHLIST_EVERY
            if tiers:
                _run_round(runner, tuple(tiers))
            if now >= next_digest:
                try:
                    runner.send_digest()
                except Exception:
                    logger.exception("digest failed; its jobs are kept for the next one")
                next_digest = next_digest_time(now, timezone)
                runner.save_state()
            _wait(runner, min(next_watchlist, next_normal, next_digest))
    except KeyboardInterrupt:
        logger.info("stopped; saved %d item(s)", runner.save_state())


def _wait(runner: LocalRunner, until: datetime) -> None:
    """Until the next scheduled job: handle button taps as they arrive (or just sleep)."""
    while (left := (until - datetime.now(UTC)).total_seconds()) > 0:
        if not runner.sends_to_telegram:
            time.sleep(left)
            return
        try:
            if runner.handle_taps(min(LONG_POLL_SECONDS, max(1, int(left)))):
                runner.save_state()
        except TelegramError:
            logger.warning("could not reach Telegram; retrying in 10 seconds")
            time.sleep(10)
