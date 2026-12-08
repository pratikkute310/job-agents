# Scripts

Thin command-line wrappers for one-off and ops tasks. The logic lives in `src/jobagents` (and is tested there); a script only parses arguments and calls it.

| Script | Does | Added in |
|---|---|---|
| `run_local.py` | runs the whole pipeline on your PC with AWS simulated; alerts go to your Telegram (see the local setup guide) | local-run PR |
| `build_companies.py` | turns a list of career-page URLs into `companies.csv` by detecting each hiring platform | Phase 1 Task 6 |
| `set_telegram_webhook.py` | registers the webhook URL and secret with Telegram | Phase 1 Task 17 |
| `forget_job.py` | makes one job "new" again, to test an alert end to end | Phase 1 Task 18 |

Run with `uv run python scripts/<name>.py --help`.
