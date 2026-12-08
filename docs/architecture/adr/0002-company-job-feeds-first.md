# 0002. Watch company hiring-platform feeds first

- **Status:** Superseded by [0005](0005-open-job-search-via-freehire.md)
- **Date:** 2026-12-07

## Context

The goal is an alert within minutes of a job being posted. Most product companies and GCCs publish on their own hiring platform (Greenhouse, Lever, Ashby, SmartRecruiters, Workday) before the job is copied to LinkedIn or Naukri. Those platforms expose public JSON feeds. Automating LinkedIn and Naukri breaks their terms and risks account restrictions.

## Decision

Company feeds are the primary source, polled every 3 minutes for a watchlist and every 30 minutes for everyone else, with no LLM on the scanning path. LinkedIn and Naukri public search is a best-effort secondary source (Phase 3).

## Consequences

- Earliest signal, public data, no account risk, and cheap plain HTTP.
- One connector per platform to build and keep working; recorded-response contract tests catch format changes.
- Companies with custom career sites need a slower HTML path (later phase).
