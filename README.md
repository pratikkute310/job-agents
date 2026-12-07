# Job Agents

[![CI](https://github.com/pratikkute310/job-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/pratikkute310/job-agents/actions/workflows/ci.yml)

A multi-agent job-search assistant that runs 24/7 on AWS for a few dollars a month.

- **Instant alerts:** watches company career feeds (Greenhouse, Lever, Ashby, SmartRecruiters, Workday) plus LinkedIn and Naukri search, and pushes new IT jobs in Pune, Bangalore and Hyderabad to Telegram within minutes.
- **Grounded resume tailoring** (Phase 2): picks the best of 3 resumes and tailors it with a LangGraph Tailor ⇄ Verifier loop that may only use facts from your own resume (RAG over a fact bank).
- **Human-approved outreach** (Phase 3): finds people for referrals and hiring managers' work emails, drafts human messages, and sends nothing without your approval.

Design: [docs/architecture/design.md](docs/architecture/design.md) · Decisions: [docs/architecture/adr/](docs/architecture/adr/) · Roadmap: [docs/ROADMAP.md](docs/ROADMAP.md)

## Status

| Phase | What | State |
|---|---|---|
| 0 | Project setup | done |
| 1 | Instant job alerts (no LLM) | next: [plan](docs/plans/phase-1-instant-alerts.md) |
| 2 | Match + tailor (LangGraph, RAG, LangSmith evals) | planned |
| 3 | People + approvals (referrals, email, MCP server) | planned |
| 4 | Close the loop (reply monitor, dashboard, observability) | planned |
| 5 | Show it (diagram, demo video, eval results) | planned |
| 6 | Optional PC Applier (Playwright) | optional |

## Architecture (Phase 1)

```
EventBridge Scheduler ──► dispatcher λ ──► SQS scan ──► scanner λ ──► SQS new-jobs ──► alerter λ ──► Telegram
   (3 min / 30 min)                                      │  ▲                           │
                                                         ▼  │                           ▼
                                                   DynamoDB snapshots            digest λ (07:30, 19:00 IST)
                                                                                 webhook λ (Skip / Watch buttons)
```

AWS `ap-south-1`, arm64 Lambda container images, no VPC, provisioned DynamoDB inside the free tier, Terraform, GitHub Actions with OIDC.

## Tech stack

Python 3.12 · uv · httpx · Pydantic v2 · boto3 · fastembed · LangGraph · LangChain · LangSmith · pgvector (Supabase) · AWS Lambda / SQS / DynamoDB / EventBridge / S3 / CloudFront / Cognito · Terraform · GitHub Actions · Docker · pytest · ruff · mypy · import-linter

## Quick start

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). Full setup: [docs/guides/local-setup.md](docs/guides/local-setup.md).

```bash
uv sync                      # create .venv and install everything
uv run pre-commit install    # lint + format on every commit
uv run poe check             # lint, format, types, architecture layers, tests (what CI runs)
```

## Repository layout

```
├── src/jobagents/          the application, in layers (top imports bottom, never the reverse)
│   ├── handlers/           AWS Lambda entry points (thin)
│   ├── mcp_server/         MCP server for Claude Desktop / Claude Code            (Phase 3)
│   ├── agents/             LangGraph agents                                       (Phase 2+)
│   ├── ingestion/          hiring-platform connectors, ATS detection, dispatcher, scanner
│   ├── alerts/             no-LLM fast filter, Telegram message formatting
│   ├── rag/                fact bank, hybrid retrieval + reranker                 (Phase 2)
│   ├── storage/            DynamoDB stores, config loading (later Postgres)
│   ├── ml/                 local embeddings (fastembed)
│   ├── llm/                model router, fallbacks, cost cap                      (Phase 2)
│   ├── integrations/       AWS and Telegram clients (later Anthropic, Gmail)
│   ├── domain/             pure models and rules, no I/O
│   └── core/               settings and metrics
├── tests/                  unit/ (mirrors src) · integration/ (handlers) · fixtures/ · smoke/
├── infra/                  Terraform: bootstrap/ · modules/app/ · envs/{staging,prod}/
├── config/                 examples/ (committed) · local/ (your real data, git-ignored)
├── scripts/                thin CLIs (build company list, set Telegram webhook, ...)
├── docs/                   architecture/ (design, ADRs) · guides/ · plans/ · runbooks/
└── .github/                CI, Dependabot, PR template
```

Details and the "where does new code go" table: [docs/architecture/project-structure.md](docs/architecture/project-structure.md).

## Privacy and security

Your profile, resumes and company list never go into git: they live in `config/local/` and in a private S3 bucket. Secrets live only in AWS SSM Parameter Store, and CI reaches AWS through GitHub OIDC with no stored keys. See [SECURITY.md](SECURITY.md).
