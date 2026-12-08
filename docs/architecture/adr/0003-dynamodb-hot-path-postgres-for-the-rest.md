# 0003. DynamoDB for the hot path, Supabase Postgres for everything else

- **Status:** Superseded by [0007](0007-local-first-single-process-with-postgres.md)
- **Date:** 2026-12-07

## Context

Scanning asks "have I seen this job?" thousands of times a day. The agents need relational data, vectors and full-text search (tracker, RAG, LangGraph checkpoints). Both must stay on free tiers, and Lambdas open many short connections.

## Decision

- **DynamoDB** (provisioned, ≤ 25 RCU/WCU in total) holds one snapshot item per company, alert idempotency keys, caps and the digest queue, with TTL-based expiry.
- **Supabase Postgres + pgvector** (Phase 2) holds everything relational and vector, reached through the transaction-mode pooler with prepared statements off.

## Consequences

- Each poll costs one DynamoDB read; Postgres is touched only when something new happens, so it stays well inside 500 MB and its connection limits.
- Two datastores to understand instead of one.
- Staging's free Supabase project pauses after 7 idle days; one click wakes it.
