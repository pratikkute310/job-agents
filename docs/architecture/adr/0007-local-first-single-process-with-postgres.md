# 0007. Run locally as one process on Postgres; decide where to deploy last

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

v3 ran on AWS Lambda with DynamoDB, SQS and EventBridge (ADRs 0001 and 0003). v4 adds long-running work: a Telegram bot, graphs that pause for days waiting for approval, and Playwright filling forms in a browser. That suits a long-running process better than 15-minute functions. Building and testing against cloud services also slowed every step.

## Decision

`uv run jobagents run` starts one Python process on the laptop with the Telegram bot (long polling), the scheduler and the graph worker. Postgres 17 with pgvector runs in Docker; SQLAlchemy 2.0 and Alembic own the schema. The deploy target is chosen at milestone M7, once the whole flow works.

## Consequences

- No cloud account or bill while building; tests run against a real Postgres locally and in CI.
- The agent only works while the laptop is on, until M7.
- One database holds jobs, people, approvals, the cost log and LangGraph checkpoints; moving to a hosted Postgres (for example Neon) later is a connection string.
