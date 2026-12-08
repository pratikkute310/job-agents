# Guide: local development setup

## 1. Tools

| Tool | Needed for | Status on this PC | How to get it |
|---|---|---|---|
| Git ≥ 2.40 | everything | ✅ 2.46 | — |
| Python 3.12 | everything | ✅ 3.12.5 | — |
| uv | dependencies, tests, tasks | ✅ 0.13.13, on PATH | — |
| Docker Desktop | Postgres (`docker compose`) | ✅ 29.9 | — |
| Node.js 24 + npm | M6 (dashboard, if built) | ✅ 24.13 | — |
| `ant` CLI | Claude sign-in (`ant auth login`); optional if you use an API key | ❌ missing | see [Claude access](#claude-access) |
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
uv run jobagents run         # the bot and the saved searches; Ctrl+C stops it
uv run jobagents find "backend Node.js roles in Pune, 3-5 years"   # one search, printed here
uv run jobagents --help      # every command
```

`jobagents` reads `.env` from the current folder (`--env-file` picks another). A variable already set in the environment wins over `.env`.

## 4. Accounts, by milestone

All have free tiers that cover personal use, except Claude (pay as you go, with a spend limit).

| Milestone | Account | Guide |
|---|---|---|
| now | GitHub repo | [github-repo.md](github-repo.md) |
| M0 | Telegram bot | [telegram-bot.md](telegram-bot.md) |
| M1 | Claude: `ant auth login`, or an Anthropic API key with a monthly spend limit | [below](#claude-access) |
| M2 | LangSmith (free Developer plan) | written with M2 |
| M4 | Brave Search API · Hunter (free plan) · Google Cloud (Gmail API) | written with M4 |

### Claude access

Searching needs Claude (Haiku): about a cent or two per search. The Claude Console account is separate from a claude.ai subscription and needs credits of its own (Console, Billing).

1. **Sign in (recommended):** install `ant`: on Windows, `go install github.com/anthropics/anthropic-cli/v2/cmd/ant@latest` (with Go installed), or the Windows zip from <https://github.com/anthropics/anthropic-cli/releases>. Then, in your own terminal, run `ant auth login` and approve in the browser tab that opens. `ant auth status` shows who is signed in. No key goes in `.env`.
2. **Or an API key:** create one at <https://platform.claude.com/settings/keys>, set a monthly spend limit there, and put `ANTHROPIC_API_KEY=...` in `.env`. A key overrides the sign-in.
3. **Try it:** `uv run jobagents find "backend Node.js roles in Pune, 3-5 years"`. The first run downloads the local matching model (bge-small, about 70 MB) into `.models/`.

If Claude Code warns that its own login is about to expire, run `/login` there first: otherwise it can switch to the `ant` sign-in and bill your Console organization.

The app also stops calling Claude for the month at `llm_monthly_budget_usd` in `profile.yaml` ($20 by default); `/status` shows the spend so far.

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
