"""Read a `.env` file of KEY=VALUE lines without printing or logging any value.

Settings only read real environment variables; the CLI applies `.env` first, so tests are
never affected by a developer's `.env`.
"""

import os
from pathlib import Path


def load_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines of a .env file; comments, blank lines and other lines are skipped.

    Values lose surrounding spaces and quotes, which a pasted token often has.
    """
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'").strip()
    return values


def apply_env_file(path: Path) -> None:
    """Put the file's values into os.environ, never overriding a variable that's already set.
    An empty value (`KEY=`) means "not set": the variable is left alone."""
    for key, value in load_env_file(path).items():
        if value:
            os.environ.setdefault(key, value)
