"""The `jobagents` command: run the agent, run one search, or upgrade the database."""

import argparse
import asyncio
import logging
import sys
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

from sqlalchemy.exc import OperationalError

from jobagents.app.runner import run_forever
from jobagents.app.wiring import build_app, close_app
from jobagents.core.envfile import apply_env_file
from jobagents.core.settings import Settings
from jobagents.storage.db import upgrade_database

NO_DATABASE = "Postgres isn't running: docker compose up -d db"


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine. On Windows psycopg's async mode needs a SelectorEventLoop."""
    if sys.platform == "win32":
        return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(coro)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobagents", description="Your AI job-search agent.")
    parser.add_argument(
        "--env-file", type=Path, default=Path(".env"), help="KEY=VALUE file (default: .env)"
    )
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.add_parser("run", help="run the Telegram bot and the scheduled searches")
    find = commands.add_parser("find", help="run one search and print the results")
    find.add_argument("prompt", help='what you are looking for, e.g. "backend Node.js in Pune"')
    commands.add_parser("db-upgrade", help="create or upgrade the database tables")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2
    apply_env_file(args.env_file)
    if args.command == "run":
        return _run(Settings())
    if args.command == "db-upgrade":
        upgrade_database(Settings().database_url)
        print("Database is up to date")
        return 0
    print(f"{args.command}: not implemented yet")
    return 1


def _run(settings: Settings) -> int:
    if not settings.telegram_bot_token.get_secret_value() or not settings.telegram_chat_id:
        print(
            "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env first "
            "(docs/guides/telegram-bot.md)",
            file=sys.stderr,
        )
        return 2
    try:
        upgrade_database(settings.database_url)
    except OperationalError:
        print(NO_DATABASE, file=sys.stderr)
        return 1
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_async(_serve(settings))
    except KeyboardInterrupt:
        print("Stopped")
    return 0


async def _serve(settings: Settings) -> None:
    ctx = await build_app(settings)
    try:
        await run_forever(ctx, asyncio.Event())
    finally:
        await close_app(ctx)


if __name__ == "__main__":
    raise SystemExit(main())
