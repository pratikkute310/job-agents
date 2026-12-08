# Scripts

Thin command-line wrappers for one-off tasks. The logic lives in `src/jobagents` (and is tested there); a script only parses arguments and calls it. Everyday commands are in the `jobagents` CLI instead (`uv run jobagents --help`).

| Script | Does |
|---|---|
| `build_companies.py` | turns a list of career-page URLs into `companies.csv` by detecting each hiring platform |

Run with `uv run python scripts/<name>.py --help`.
