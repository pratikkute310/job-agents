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

## 5. Run it on your laptop

`scripts/run_local.py` runs the real Lambda code on your PC. AWS is simulated in memory (moto), so no AWS account is used.

1. Put your Telegram details in `.env` (git-ignored): `TELEGRAM_BOT_TOKEN=` and `TELEGRAM_CHAT_ID=`. See [telegram-bot.md](telegram-bot.md).
2. Check the bot reaches your phone:
   ```powershell
   uv run python scripts/run_local.py --test-alert
   ```
3. Start it, and leave the window open:
   ```powershell
   uv run python scripts/run_local.py
   ```
   Watchlist companies are scanned every 3 minutes, the rest every 30; digests go out at 07:30 and 19:00. Press Ctrl+C to stop.

The first scan of each company is silent: it only remembers what is already listed, and later scans alert you to jobs that are new. What it remembers is saved in `local_cache/state.json`, so a restart carries on where it stopped, and jobs posted while the PC was off are alerted when it starts again. Delete that file to start over.

| Option | Does |
|---|---|
| `--once` | scan every company once, then stop |
| `--dry-run` | print alerts in the window instead of sending them |
| `--test-alert` | send one sample alert, then stop |
| `--config`, `--env-file`, `--state-file`, `--model-dir` | other paths (defaults: `config/local`, `.env`, `local_cache/state.json`, `.models`) |

The Skip and Watch buttons work while it runs (it asks Telegram for taps, because a PC has no public webhook address). Once the AWS webhook is registered in Task 17, Telegram stops answering those requests, so local button taps stop working then.

## 6. Rules that keep this cheap and private

- Personal data lives only in `config/local/` (git-ignored) and the private S3 config bucket.
- In AWS, secrets live only in SSM Parameter Store. The one exception is local runs: `.env` (git-ignored) holds your Telegram token and chat id, and `run_local.py` passes them only to the simulated SSM.
- Never create: NAT Gateway, load balancers, EKS, RDS, Elastic IPs, Secrets Manager secrets, GPU instances.
- A new paid service needs a line in the design's cost table first.
