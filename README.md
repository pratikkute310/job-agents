# Job Agents

[![CI](https://github.com/pratikkute310/job-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/pratikkute310/job-agents/actions/workflows/ci.yml)

A personal AI job-search agent. You describe the jobs you want in a Telegram message, and it:

1. **finds** matching openings anywhere (freehire's job search plus the career boards of companies you watch), drops duplicates and anything older than 7 days;
2. **scores** your fit with each one (0–100, with reasons and keyword coverage) and keeps the ones above 70;
3. **tailors** your resume to the job, in your own template, using only facts from your real resume;
4. **applies** to Greenhouse, Lever and Ashby forms after you tap Approve;
5. **finds people** at the company who could refer you, and their work emails;
6. **drafts** a short, human-sounding referral email and LinkedIn note;
7. **sends** the email after you approve it (LinkedIn notes you send yourself);
8. **tracks** every application, contact and reply, with one follow-up after 5 days.

Nothing goes out without your tap. Claude usage runs about $10–15 a month, with a hard monthly cap in code.

Design: [docs/architecture/design.md](docs/architecture/design.md) · Decisions: [docs/architecture/adr/](docs/architecture/adr/) · Roadmap: [docs/ROADMAP.md](docs/ROADMAP.md)

## Status

| # | Milestone | State |
|---|---|---|
| M0 | Clean slate: Postgres, migrations, settings, `jobagents` CLI, bot with `/status` | done ([PR #9](https://github.com/pratikkute310/job-agents/pull/9)) |
| M1 | Find and score: `/find <prompt>` returns scored jobs; saved searches twice a day | done, in review ([plan](docs/plans/v4-m0-m1-find-and-score.md)) |
| M2 | Tailored resume PDFs and approval cards | planned |
| M3 | Applying to Greenhouse, Lever and Ashby | planned |
| M4 | Referral people, emails and outreach | planned |
| M5 | Reply tracking and follow-ups | planned |
| M6 | MCP server, evals, demo | planned |
| M7 | Deploy | planned |

## How it runs

```
 Telegram ⇄ bot ─┐                     ┌─ freehire API, ATS connectors
 Scheduler ──────┼─► LangGraph graphs ─┼─ Claude (Haiku 5.5 / Sonnet 5.5)
                 │   (search, job,     ├─ Playwright (forms, PDF render)
 CLI ────────────┘    outreach)        ├─ Brave Search, Hunter
                          │            └─ Gmail API
                     Postgres + pgvector (jobs, people, approvals,
                                          checkpoints, cost log)
```

One process on your laptop (`uv run jobagents run`) runs the Telegram bot, the scheduler (saved searches at 09:00 and 18:00 IST) and the graphs. Postgres runs in Docker. Where it's deployed is decided at the end (M7).

## Tech stack

Python 3.12 · uv · LangGraph · Anthropic SDK (Claude Haiku 5.5 and Sonnet 5.5, structured outputs) · Postgres 17 + pgvector · SQLAlchemy 2.0 (async) + Alembic · httpx · Pydantic v2 · fastembed · Playwright · Docker · pytest + respx · ruff · mypy --strict · import-linter · GitHub Actions

## Quick start

Requires Python 3.12, [uv](https://docs.astral.sh/uv/) and Docker Desktop. Full setup: [docs/guides/local-setup.md](docs/guides/local-setup.md).

```powershell
docker compose up -d db      # Postgres with pgvector on port 5433
uv sync                      # create .venv and install everything
Copy-Item .env.example .env  # then add your Telegram bot token and chat id
ant auth login               # Claude access (or an API key in .env); see the setup guide
uv run jobagents run         # start the bot; send it /status on Telegram
```

## Using it

On Telegram, type what you want, for example *backend Node.js or Java roles in Pune or Bangalore, 3–5 years*. The bot answers "🔎 Searching…" and a minute or two later sends the new jobs that fit you best (fit 70 or more), each linking to its apply page, with why it fits and how many of the job's keywords your resume covers.

| Command | What it does |
|---|---|
| `/find <what>` | the same as typing it |
| `/save` | rerun your last search every day at 09:00 and 18:00 (IST); you only hear about new jobs |
| `/searches` | list saved searches |
| `/unsave <id>` | stop one |
| `/status` | jobs stored, Claude spend this month against the cap, saved searches |

From a terminal, `uv run jobagents find "backend Node.js roles in Pune, 3–5 years"` prints the same list; `--send` also posts it to Telegram.

A search costs a cent or two: one Claude Haiku call reads your prompt and at most 40 calls score the closest jobs, after a free local model has dropped the rest. Claude calls stop for the month at `llm_monthly_budget_usd` in `profile.yaml` ($20 by default).

Before every push: `uv run poe check` (lint, format, types, architecture layers, tests; what CI runs).

## Repository layout

```
├── src/jobagents/          the application, in layers (top imports bottom, never the reverse)
│   ├── app/                the jobagents CLI, process wiring, the run loop
│   ├── bot/                Telegram commands, button taps, message formatting
│   ├── graphs/             LangGraph graphs: search, job, outreach              (M1+)
│   ├── search/             prompt to filters, sources, prefilter, scoring       (M1)
│   ├── llm/                Claude client, prices, cost log and monthly cap      (M1)
│   ├── storage/            Postgres tables, migrations, stores; config files
│   ├── ml/                 local embeddings (fastembed)
│   ├── integrations/       freehire, ATS connectors, Telegram (later Brave, Hunter, Gmail)
│   ├── domain/             pure models and rules, no I/O
│   └── core/               settings and .env loading
├── tests/                  unit/ (mirrors src) · integration/ (real Postgres) · fixtures/
├── config/                 examples/ (committed) · local/ (your real data, git-ignored)
├── docker/ · docker-compose.yml   local Postgres
├── scripts/                thin CLIs (build the company list)
├── docs/                   architecture/ (design, ADRs) · guides/ · plans/
└── .github/                CI (with a Postgres service), Dependabot, PR template
```

Details and the "where does new code go" table: [docs/architecture/project-structure.md](docs/architecture/project-structure.md).

## Privacy and security

Your profile, resumes, company list and answers never go into git: they live in `config/local/`. Secrets (bot token, API keys) live only in the git-ignored `.env`. Contact details are never put into Claude prompts or traces. See [SECURITY.md](SECURITY.md).
