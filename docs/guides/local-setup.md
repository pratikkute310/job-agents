# Guide: local development setup

## 1. Tools

| Tool | Needed for | Status on this PC | How to get it |
|---|---|---|---|
| Git ≥ 2.40 | everything | ✅ 2.46 | — |
| Python 3.12 | everything | ✅ 3.12.5 | — |
| uv | dependencies, tests, tasks | ✅ 0.13.13, on PATH | — |
| Docker Desktop | Postgres (`docker compose`) | ✅ 29.9 | — |
| Node.js 24 + npm | M6 (dashboard, if built) | ✅ 24.13 | — |
| `ant` CLI | Claude sign-in for M1 (`ant auth login`) | not needed yet | written with M1 |
| GitHub CLI | optional | ❌ missing | <https://cli.github.com> |

Terminals opened before a PATH change won't see new tools; open a new one. Check everything:

```powershell
git --version; python --version; uv --version; docker --version
```

## 2. First-time project setup

```powershell
cd D:\Job-automation
uv sync                      # creates .venv with all runtime + dev dependencies
uv run pre-commit install    # lint + format on every commit
docker compose up -d db      # Postgres 17 + pgvector on localhost:5433 (start Docker Desktop first)
uv run poe check             # lint, format, types, architecture layers, tests
```

`docker compose up -d db` creates two databases on first start: `jobagents` for the app and `jobagents_test` for the tests. The data survives restarts in the `pgdata` volume. `docker compose down` stops it; `docker compose down -v` also deletes the data.

Your private settings and config (all git-ignored):

```powershell
Copy-Item .env.example .env
Copy-Item -Recurse config\examples\* config\local\
```

Then put your Telegram bot token and chat id in `.env` ([telegram-bot.md](telegram-bot.md)), and edit `config\local\profile.yaml` and the resumes in `config\local\resumes\`. See [config/README.md](../../config/README.md).

## 3. Run it

```powershell
uv run jobagents db-upgrade  # create or upgrade the tables (run also does this on start)
uv run jobagents run         # the bot; send it /status on Telegram, Ctrl+C stops it
uv run jobagents --help      # every command
```

`jobagents` reads `.env` from the current folder (`--env-file` picks another). A variable already set in the environment wins over `.env`.

## 4. Accounts, by milestone

All have free tiers that cover personal use, except Claude (pay as you go, with a spend limit).

| Milestone | Account | Guide |
|---|---|---|
| now | GitHub repo | [github-repo.md](github-repo.md) |
| M0 | Telegram bot | [telegram-bot.md](telegram-bot.md) |
| M1 | Claude: `ant auth login`, or an Anthropic API key with a monthly spend limit | written with M1 |
| M2 | LangSmith (free Developer plan) | written with M2 |
| M4 | Brave Search API · Hunter (free plan) · Google Cloud (Gmail API) | written with M4 |

## 5. Daily commands

```powershell
uv run poe check              # everything CI runs; do this before every push
uv run poe test               # tests (skips slow ones; needs the db container)
uv run poe test-slow          # tests that download the embedding model or hit the network
uv run poe lint               # ruff
uv run poe format             # auto-format
uv run poe typecheck          # mypy --strict
uv run poe layers             # architecture layer rules
uv add <package>              # add a runtime dependency
uv add --dev <package>        # add a dev dependency
```

Tests use `jobagents_test`; set `TEST_DATABASE_URL` to point them somewhere else. If Postgres isn't running, they stop with "Postgres isn't running: docker compose up -d db".

## 6. Rules that keep this cheap and private

- Personal data lives only in `config/local/` (git-ignored).
- Secrets live only in `.env` and `local_cache/` (both git-ignored). Never paste a token into code, chat or a screenshot.
- Contact details never go into Claude prompts or traces.
- A new paid service needs a line in the design's cost section first.
