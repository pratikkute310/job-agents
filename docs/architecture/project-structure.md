# Project structure

```
job-agents/
├── .github/
│   ├── workflows/ci.yml            lint, format, types, layers, tests on every PR
│   ├── workflows/deploy.yml        build image → staging → smoke test → prod (Phase 1 Task 17)
│   ├── dependabot.yml              weekly dependency and Actions updates
│   └── pull_request_template.md
├── src/jobagents/                  the application (one package, layered; see below)
├── tests/
│   ├── unit/                       mirrors src/jobagents/
│   ├── integration/handlers/       Lambda handlers end to end, in-process
│   ├── fixtures/                   recorded job-board API responses
│   └── smoke/                      events for the deployed staging stack
├── infra/
│   ├── bootstrap/                  one-time: state bucket, ECR, GitHub OIDC role
│   ├── modules/app/                the serverless stack as a reusable module
│   └── envs/{staging,prod}/        one root module and one state file per environment
├── config/
│   ├── examples/                   public sample profile, companies, resume (committed)
│   └── local/                      your real ones (git-ignored)
├── scripts/                        thin CLIs over package code
├── docs/
│   ├── architecture/               design, this file, ADRs
│   ├── guides/                     local setup, Telegram bot, AWS account, GitHub repo
│   ├── plans/                      one implementation plan per phase
│   ├── runbooks/                   go-live and operations
│   └── ROADMAP.md
├── Dockerfile                      one arm64 Lambda image for every handler (Phase 1 Task 14)
├── pyproject.toml · uv.lock        dependencies, tool config, task runner
├── CONTRIBUTING.md · SECURITY.md
└── README.md
```

## The package: `src/jobagents/`

| Package | Responsibility | Phase |
|---|---|---|
| `localrun.py` | runs the handlers on your laptop with AWS simulated by moto (`scripts/run_local.py`); never deployed | 1 |
| `handlers/` | AWS Lambda entry points: parse the event, wire dependencies, call services. No logic | 1 |
| `mcp_server/` | MCP server exposing jobs, pipeline status and approvals to Claude | 3 |
| `agents/` | LangGraph graphs: Matcher, Tailor ⇄ Verifier, Referral & Outreach, Planner, Reply Monitor | 2–4 |
| `ingestion/` | finding jobs: `connectors/` (one per hiring platform), ATS detection, dispatcher, scanner | 1 |
| `alerts/` | the no-LLM fast filter and Telegram message formatting | 1 |
| `rag/` | resume fact bank, hybrid retrieval (pgvector + full-text + reranker) | 2 |
| `storage/` | DynamoDB stores (snapshots, alerts), user config loading; later Postgres repositories | 1 |
| `ml/` | local CPU models through fastembed: embeddings, later the reranker | 1 |
| `llm/` | model router: `init_chat_model`, fallbacks, prompt caching, cost cap | 2 |
| `integrations/` | thin clients for AWS and Telegram; later Anthropic, Gmail, web search | 1 |
| `domain/` | pure models and rules: `Company`, `Job`, `Profile`, location and text parsing | 1 |
| `core/` | settings (`JA_*` env vars) and metrics | 1 |

## Layers

A package may import from the layers **below** it, never above. Packages on the same row are siblings and must not import each other. `uv run lint-imports` checks this in CI (contract in `pyproject.toml`).

```
localrun                         local runs only: calls the handlers
handlers · mcp_server            entry points
agents                           orchestration (LangGraph)
ingestion · alerts · rag         use cases
storage · ml · llm               persistence and models
integrations                     external service clients
domain · core                    pure code, no I/O
```

**Why:** the domain stays testable without mocks; swapping a datastore or provider touches one package; Lambda handlers can't grow hidden business logic; and the rule is checked by a machine, not by memory.

## Where things go

| You're adding… | Put it in |
|---|---|
| a new hiring platform | `ingestion/connectors/<name>.py` + `tests/unit/ingestion/connectors/test_<name>.py` + a recorded fixture |
| a new Lambda | `handlers/<name>.py` + `tests/integration/handlers/test_<name>.py` + a function in `infra/modules/app/lambda.tf` |
| a new external API | `integrations/<name>.py` |
| a new table or bucket access pattern | `storage/` |
| a new agent | `agents/<name>/` (graph, nodes, prompts) |
| a setting | `core/settings.py` (`JA_*`) and `.env.example` |
| a decision that's hard to reverse | `docs/architecture/adr/NNNN-title.md` |
