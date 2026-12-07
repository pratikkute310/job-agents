# Guide: local development setup

## 1. Tools

| Tool | Needed for | Status on this PC | How to get it |
|---|---|---|---|
| Git ≥ 2.40 | everything | ✅ 2.46 | — |
| Python 3.12 | everything | ✅ 3.12.5 | — |
| uv | dependencies, tests, tasks | ✅ 0.13.13, on PATH | — |
| Terraform ≥ 1.10 | Phase 1 Tasks 15–16 | ✅ 1.17.3 in `%LOCALAPPDATA%\Programs\terraform` | — |
| Docker Desktop | Phase 1 Task 14 (Lambda image) | ✅ 29.9 | — |
| AWS CLI ≥ 2.32 | Phase 1 Tasks 15–18 | ❌ missing | [aws-account.md](aws-account.md) step 6 |
| Node.js 24 + npm | Phase 4 (dashboard) | ✅ 24.13 | — |
| GitHub CLI | optional | ❌ missing | <https://cli.github.com> |
| Ollama | Phase 4 (open-model bake-off) | not needed yet | <https://ollama.com> |

Terminals opened before the PATH change won't see `uv` or `terraform`; open a new one. Check everything:

```powershell
git --version; python --version; uv --version; docker --version; terraform version; aws --version
```

## 2. First-time project setup

```powershell
cd D:\Job-automation
uv sync                      # creates .venv with all runtime + dev dependencies
uv run pre-commit install    # lint + format on every commit
uv run poe check             # lint, format, types, architecture layers, tests
```

Your private config (git-ignored):

```powershell
Copy-Item -Recurse config\examples\* config\local\
Copy-Item .env.example .env
```

Then edit `config\local\profile.yaml`, put your 3 resumes in `config\local\resumes\` as plain text (for example `backend.txt`, `ai.txt`, `fullstack.txt`), and list them under `resumes:`. See [config/README.md](../../config/README.md).

## 3. Accounts, by phase

All have free tiers that cover personal use.

| Phase | Account | Guide |
|---|---|---|
| now | GitHub repo | [github-repo.md](github-repo.md) |
| 1 | Telegram bot | [telegram-bot.md](telegram-bot.md) |
| 1 | AWS account | [aws-account.md](aws-account.md) |
| 2 | Anthropic API (set a monthly spend limit) · Supabase (2 free projects with `vector`) · LangSmith (free Developer plan) | written with the Phase 2 plan |
| 3 | Google Cloud (Gmail API + Pub/Sub) · a web-search API | written with the Phase 3 plan |
| 4 | a domain (optional, ~$1/month) | — |

## 4. Daily commands

```powershell
uv run poe check              # everything CI runs; do this before every push
uv run poe test               # tests (skips slow ones)
uv run poe test-slow          # tests that download the embedding model or hit the network
uv run poe lint               # ruff
uv run poe format             # auto-format
uv run poe typecheck          # mypy --strict
uv run poe layers             # architecture layer rules
uv add <package>              # add a runtime dependency
uv add --dev <package>        # add a dev dependency
```

## 5. Rules that keep this cheap and private

- Personal data lives only in `config/local/` (git-ignored) and the private S3 config bucket.
- Secrets live only in SSM Parameter Store. `.env` holds parameter **names**, never values.
- Never create: NAT Gateway, load balancers, EKS, RDS, Elastic IPs, Secrets Manager secrets, GPU instances.
- A new paid service needs a line in the design's cost table first.
