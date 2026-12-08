# 0008. Orchestrate with LangGraph, call Claude through the Anthropic SDK

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

A job moves through steps that can pause for days (tailor, approve, apply, find people, approve each email) and must resume exactly where it stopped, even after a restart. Each step calls Claude for structured output. The options were TypeScript on a fresh repo, Claude Managed Agents, or Python with LangGraph on this repo, which keeps its connectors, Telegram client, tests and CI.

## Decision

Python with LangGraph. Graph state is saved by LangGraph's Postgres checkpointer, and an approval tap resumes a paused graph. Inside each node, Claude is called through the official Anthropic Python SDK with structured outputs (`client.messages.parse`), not through LangChain chat wrappers. Haiku 5.5 scores and checks; Sonnet 5.5 writes.

## Consequences

- Pause and resume, retries and tracing come from LangGraph; prompts, models and cost logging stay in plain SDK calls that are easy to test with a fake.
- Every Claude call logs tokens and cost, and a monthly hard cap ($20 by default) stops work before the bill grows.
- The project leans on Python, your second language after Node.js and Java.
