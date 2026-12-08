# Project structure

```
job-agents/
├── .github/
│   ├── workflows/ci.yml            lint, format, types, layers, tests (with a Postgres service)
│   ├── dependabot.yml              weekly dependency and Actions updates
│   └── pull_request_template.md
├── src/jobagents/                  the application (one package, layered; see below)
├── tests/
│   ├── unit/                       mirrors src/jobagents/; HTTP faked with respx
│   ├── integration/                stores and graphs against real Postgres
│   └── fixtures/                   recorded job-board API responses
├── config/
│   ├── examples/                   public sample profile, companies, resume (committed)
│   └── local/                      your real ones (git-ignored)
├── docker/initdb/                  creates the test database on first start
├── docker-compose.yml              Postgres 17 + pgvector on port 5433
├── scripts/                        thin CLIs over package code
├── docs/
│   ├── architecture/               design, this file, ADRs
│   ├── guides/                     local setup, Telegram bot, GitHub repo
│   ├── plans/                      one implementation plan per milestone or two
│   └── ROADMAP.md
├── pyproject.toml · uv.lock        dependencies, tool config, task runner
├── .env.example                    the settings; copy to .env (git-ignored)
├── CONTRIBUTING.md · SECURITY.md
└── README.md
```

## The package: `src/jobagents/`

| Package | Responsibility | Milestone |
|---|---|---|
| `app/` | the `jobagents` CLI, building the app's pieces (`wiring.py`), the long-running loop (`runner.py`), later the scheduler | M0 |
| `bot/` | Telegram commands and button taps, the polling loop, message formatting | M0 |
| `graphs/` | LangGraph graphs: search, job (tailor, approve, apply), outreach | M1+ |
| `search/` | prompt to filters, job sources, the rule and embedding prefilter, scoring | M1 |
| `llm/` | the Claude client (structured outputs), model prices, cost log and monthly cap | M1 |
| `storage/` | Postgres tables (`tables.py`), Alembic migrations, stores (`jobs.py`, …), config-file loading | M0 |
| `ml/` | local CPU models through fastembed: embeddings | v3 |
| `integrations/` | thin clients: freehire, ATS connectors (`ats/`), Telegram; later Brave, Hunter, Gmail, the browser | M0 |
| `domain/` | pure models and rules: `Company`, `Job`, `Profile`, location and text parsing | v3 |
| `core/` | settings (`Settings`, read from environment variables) and `.env` loading | M0 |

Packages to come: `resume/` (M2), `apply/` (M3), `people/` and `outreach/` (M4), each in the use-case layer next to `search/`.

## Layers

A package may import from the layers **below** it, never above. Packages on the same row are siblings and must not import each other. `uv run lint-imports` checks this in CI (contract in `pyproject.toml`).

```
app                              CLI, process wiring
bot                              Telegram
graphs                           orchestration (LangGraph)
search                           use cases
llm                              Claude, cost cap
storage · ml                     persistence and local models
integrations                     external service clients
domain · core                    pure code, no I/O
```

**Why:** the domain stays testable without mocks; swapping a datastore or provider touches one package; the bot and CLI can't grow hidden business logic; and the rule is checked by a machine, not by memory.

## Where things go

| You're adding… | Put it in |
|---|---|
| a new hiring platform | `integrations/ats/<name>.py` + `tests/unit/integrations/ats/test_<name>.py` + a recorded fixture |
| a new external API | `integrations/<name>.py`, tested with respx |
| a new table or column | `storage/tables.py` + a new migration in `storage/migrations/versions/` |
| a new query | a store in `storage/` + a test in `tests/integration/storage/` |
| a new bot command | `bot/bot.py` (+ the service it calls in `app/wiring.py`) |
| a new graph | `graphs/<name>.py` |
| a setting | `core/settings.py` and `.env.example` |
| a decision that's hard to reverse | `docs/architecture/adr/NNNN-title.md` |
