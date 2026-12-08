"""The `jobagents` command: run the agent, run one search, or upgrade the database."""

import argparse
import asyncio
import sys
from collections.abc import Coroutine
from pathlib import Path
from typing import Any, TypeVar

from jobagents.core.envfile import apply_env_file

T = TypeVar("T")


def run_async(coro: Coroutine[Any, Any, T]) -> T:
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
    print(f"{args.command}: not implemented yet")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
