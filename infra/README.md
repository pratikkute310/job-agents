# Infrastructure (Terraform)

```
infra/
├── bootstrap/        run once by hand: Terraform state bucket, ECR repository, GitHub OIDC deploy role
├── modules/
│   └── app/          the whole serverless stack as one reusable module
│                     (Lambdas, SQS + DLQs, DynamoDB, EventBridge Scheduler, S3, IAM, alarms, budgets)
└── envs/
    ├── staging/      root module: backend + module "app" + terraform.tfvars (dry-run, schedules off)
    └── prod/         root module: backend + module "app" + terraform.tfvars (live)
```

- **Why envs + modules:** staging and prod run the same code with different variables, and each has its own state file (`jobagents/staging.tfstate`, `jobagents/prod.tfstate`), so a staging mistake can't touch prod.
- **Deploys:** GitHub Actions runs `terraform apply` on merge to `main` (staging, then prod after your approval). Locally you only run `bootstrap` once, and `plan` when curious.
- **Region:** `ap-south-1` (Mumbai).
- **Never create:** NAT Gateway, load balancers, EKS, RDS, Elastic IPs, Secrets Manager secrets, GPU instances. CI greps for them.

Built in Phase 1 Tasks 15–16 (see `docs/plans/phase-1-instant-alerts.md`).
