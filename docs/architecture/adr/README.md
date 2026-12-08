# Architecture Decision Records

Short records of decisions that are hard to reverse: the context, the decision, and its consequences. New ADRs copy [template.md](template.md) and take the next number. An ADR is never edited after it's accepted, except to mark it superseded; a later ADR replaces it.

| # | Decision | Status |
|---|---|---|
| [0001](0001-serverless-on-aws-lambda.md) | Serverless on AWS Lambda, not Kubernetes | Superseded by [0007](0007-local-first-single-process-with-postgres.md) |
| [0002](0002-company-job-feeds-first.md) | Company hiring-platform feeds are the primary job source | Superseded by [0005](0005-open-job-search-via-freehire.md) |
| [0003](0003-dynamodb-hot-path-postgres-for-the-rest.md) | DynamoDB for the hot path, Supabase Postgres for everything else | Superseded by [0007](0007-local-first-single-process-with-postgres.md) |
| [0004](0004-telegram-for-alerts-and-approvals.md) | Telegram for alerts and approvals | Accepted |
| [0005](0005-open-job-search-via-freehire.md) | Search the open job market through freehire, from a prompt | Accepted |
| [0006](0006-approve-each-and-user-sent-linkedin.md) | Approve every application and email; LinkedIn notes are sent by you | Accepted |
| [0007](0007-local-first-single-process-with-postgres.md) | Run locally as one process on Postgres; decide where to deploy last | Accepted |
| [0008](0008-langgraph-with-the-anthropic-sdk.md) | Orchestrate with LangGraph, call Claude through the Anthropic SDK | Accepted |
