# 0001. Run on AWS Lambda, not Kubernetes

- **Status:** Superseded by [0007](0007-local-first-single-process-with-postgres.md)
- **Date:** 2026-12-07

## Context

The system must run 24/7 with low latency for one user, at close to zero cost. Its work is bursty: short scans every few minutes, then nothing. A managed Kubernetes control plane (EKS) alone costs about $73/month; a NAT Gateway for private subnets about $35/month.

## Decision

Every compute piece is an AWS Lambda (arm64 container image from ECR), triggered by EventBridge Scheduler and SQS, deployed with Terraform from GitHub Actions. Lambdas run outside any VPC.

## Consequences

- Idle cost is $0; the expected load fits inside Lambda, SQS and EventBridge's permanent free allowances.
- Scaling, retries and dead-letter queues come from SQS instead of our own code.
- Limits we accept: 15-minute maximum run time (long agent runs pause via LangGraph checkpoints instead), cold starts of a second or two, and a low default concurrency quota on new accounts.
- Revisit if a workload needs long-lived connections or GPUs.
