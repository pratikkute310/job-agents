# 0005. Search the open job market through freehire, from a prompt

- **Status:** Accepted
- **Date:** 2026-12-08

## Context

v3 watched a hand-made list of 46 companies. Most good openings are at companies on no such list. You want to describe the jobs you want in plain words and have the agent search everywhere. Scraping LinkedIn or Naukri breaks their terms and gets blocked. freehire (freehire.me) aggregates postings from many boards and offers a free, keyless search API for personal, non-commercial use (300 requests a minute per IP), with facet filters for skills, cities, experience and posting age.

## Decision

`/find <prompt>` turns the prompt into typed filters (Claude Haiku), searches freehire's `/api/v1/jobs/search`, and also scans the watched companies' own boards with the existing connectors. Results are de-duplicated by the real apply URL (after freehire's redirect), then by company, title and city.

## Consequences

- One free API covers most of the market; the watched-company connectors still catch postings freehire misses.
- freehire ignores unknown parameters silently, so the client treats `meta.ignored_params` as an error instead of returning unfiltered jobs.
- The project depends on a free service it doesn't control. The client sits behind an interface, so another source can be added if freehire changes its terms or shuts down.
