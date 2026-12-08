# Roadmap: from setup to a deployed multi-agent system

Spec: [architecture/design.md](architecture/design.md) (v3, §11). Core build ≈ 7–8 weeks part-time; dates are targets.

| # | Phase | Target dates | Plan |
|---|---|---|---|
| 0 | Project setup | Dec 7 | ✅ this branch (`chore/project-setup`) |
| 1 | Instant alerts | Dec 8 – Dec 21 | [Phase 1 plan](plans/phase-1-instant-alerts.md) (18 tasks) |
| 2 | Match + tailor | Dec 22 – Jan 4 | written when Phase 1 is live |
| 3 | People + approvals | Jan 5 – Jan 15 | written when Phase 2 is live |
| 4 | Close the loop | Jan 16 – Jan 26 | written when Phase 3 is live |
| 5 | Show it | Jan 27 – Jan 29 | written when Phase 4 is live |
| 6 | *Optional:* PC Applier | February | only if you still want it |

Each phase ships something you use every day, so the project is useful (and demo-able) from week 2 on.

---

## Phase 0: Project setup ✅

- uv project with a layered `src/jobagents` package; the layers are enforced in CI by import-linter ([project-structure.md](architecture/project-structure.md))
- ruff, mypy (strict), pytest (unit + integration) with respx and moto, pre-commit, `poe` task runner
- GitHub Actions CI, Dependabot, PR template, CONTRIBUTING and SECURITY policies
- Terraform layout: `bootstrap/`, `modules/app/`, `envs/{staging,prod}/`
- `config/examples/` (committed) and `config/local/` (git-ignored)
- Docs: design, 4 ADRs, guides (local setup, GitHub, Telegram, AWS), Phase 1 plan, this roadmap
- On this PC: uv on PATH, Terraform 1.17.3 installed

**Your to-dos before Phase 1 Task 15:** [create the Telegram bot](guides/telegram-bot.md), [create and secure the AWS account](guides/aws-account.md) (installs the AWS CLI), and [finish the GitHub settings](guides/github-repo.md).

---

## Phase 1: Instant alerts (no LLM)

**Builds:** company feed connectors (Greenhouse, Lever, Ashby, SmartRecruiters, Workday) · ATS detection · DynamoDB snapshots with silent baseline and 45-day memory · scanner · fast filter (rules + local embeddings) · Telegram alerts with Skip / Watch buttons · digests at 07:30 and 19:00 IST · Terraform for staging + prod · GitHub Actions deploy with OIDC.

**Done when:** a real job posted at a watchlist company reaches your phone in ≤ 5 minutes, deployed by GitHub Actions.

**Order:** develop → test the whole pipeline on your laptop (PR 4b) → deploy. The AWS account is needed only from Task 15's first `terraform apply`.

**Pull requests** (one branch each, merged in order):

| PR | Branch | Plan tasks | You can see it work when… |
|---|---|---|---|
| 1 | `feat/core` | 1–3: models, settings, location/text parsing, config | `pytest` passes on parsing of messy locations |
| 2 | `feat/connectors` | 4–6: connector framework, 5 platforms, ATS detection, `build_companies` script | the script turns a list of career URLs into `companies.csv` |
| 3 | `feat/scanner` | 7–8: snapshot store, scanner | a local scan of the example companies finds jobs, and a second scan finds none |
| 4 | `feat/alerts` | 9–13: alert store, dispatcher, fast filter, Telegram, digest, webhook | a dry-run prints the alerts that would be sent |
| 4b | `feat/local-run` | added: run the whole pipeline on your laptop, AWS simulated in memory | `scripts/run_local.py` sends real alerts to your phone, no AWS account needed |
| 5 | `infra/aws` | 14–16: Dockerfile, Terraform bootstrap, app stack | `terraform apply` builds staging; nothing costs money |
| 6 | `ci/deploy` | 17–18: deploy pipeline, webhook script, go-live runbook | merge to `main` deploys; first real alert on your phone |

**You provide:** Telegram bot token and chat id, AWS account, your profile + 3 resumes + target company list in `config/local/`.

---

## Phase 2: Match + tailor (LangGraph, RAG, evals)

**Builds:**
- **Fact bank:** your 3 resumes split into one fact per chunk with ids, stored in Supabase pgvector
- **Hybrid retrieval:** pgvector + Postgres full-text → MiniLM cross-encoder reranker
- **Matcher agent:** fit score 0–100 with reasons; picks which resume to use (Haiku 5.5, structured output)
- **Tailor ⇄ Verifier graph:** LangGraph reflection loop, max 2 rounds. The Verifier rejects any claim without a fact id (Sonnet 5.5 tailors, Haiku 5.5 verifies)
- **Output:** DOCX + PDF in S3; a **Tailor** button on each Telegram alert
- **Model router:** `init_chat_model`, `with_fallbacks`, prompt caching, cost logging, monthly hard cap
- **LangSmith:** tracing (resume text masked), datasets, evaluators, and an **eval gate in CI** for prompt and model changes

**Done when:** tapping **Tailor** returns a verified PDF in under 2 minutes; the matcher agrees with your labels ≥ 80% of the time; the honesty eval finds 0 invented facts.

**You provide:** Anthropic API key (with a spend limit), 2 Supabase projects, a LangSmith key, and ~30 jobs labelled good / maybe / bad for the eval set.

---

## Phase 3: People + approvals

**Builds:**
- **Referral & Outreach agent** (ReAct + MCP tools): finds 2–4 people (alumni > same team > same office > recruiter), finds or verifies a work email, drafts a referral note, follow-up and email
- **Planner (supervisor graph):** spends the daily caps on the best jobs
- **Approvals:** `interrupt()` / resume with the Postgres checkpointer; one-tap approve in Telegram; approved text locked by hash
- **Gmail send** through the Gmail API
- **LinkedIn/Naukri** public-search polling (best effort)
- **job-agents MCP server:** `search_jobs`, `get_job`, `pipeline_status`, `list_drafts`, `approve_draft`; usable from Claude Desktop and Claude Code
- **Caps and quiet hours** for every outbound action; idempotency keys

**Done when:** the first referral asks and emails go out after your approval, with no duplicates and no cap breaches.

**You provide:** Google Cloud project (Gmail API + Pub/Sub), a web-search API key.

---

## Phase 4: Close the loop

**Builds:**
- **Reply Monitor:** Gmail push → Pub/Sub → classifies replies → updates the tracker → Telegram alert; a weekly renewal of the Gmail push
- **Dashboard:** Next.js static export on S3 + CloudFront with a Cognito login. Three screens: live feed, draft review, stats (alert delay, funnel, cost per job); plus a **demo mode** on fake data
- **Observability:** X-Ray / OpenTelemetry, CloudWatch alarms → Telegram, dead-letter redrive
- **Ollama bake-off:** Haiku vs a local open model on the matcher eval; keep whichever passes more cheaply
- Cost tuning

**Done when:** the dashboard shows real alert delay, funnel and cost per job, and the demo URL works.

---

## Phase 5: Show it

- README with an architecture diagram and measured numbers
- A 2-minute demo video
- An eval results table (matcher accuracy, 0 invented facts, alert latency p50/p95)
- A blog or LinkedIn post
- Fill in the resume bullet (design §13) with your real numbers

**Done when:** every number in your resume bullet comes from the dashboard or the eval results.

---

## Phase 6 (optional): PC Applier

Playwright on your PC with its own Chrome profile: LinkedIn invites and messages, Naukri / Easy Apply / Greenhouse form fill, **stopping before Submit** until you approve. This is the riskiest phase for your accounts (design §7), so it comes last and stays optional.

**Done when:** 10 approved applications are submitted, none over the caps.

---

## How we work

**Branches and PRs**
- `main` is always deployable; CI must pass before a merge.
- Branch names: `feat/…`, `fix/…`, `infra/…`, `ci/…`, `docs/…`, `chore/…`. One PR per row in the phase tables.
- Each task is test-first: write the failing test, make it pass, commit.
- Commit messages follow Conventional Commits (`feat: …`, `fix: …`).

**Definition of done (every PR)**
- [ ] Tests written first and passing; slow / network tests marked `@pytest.mark.slow`
- [ ] `uv run poe check` passes (lint, format, types, architecture layers, tests), locally and in CI
- [ ] No personal data, tokens or keys in the diff
- [ ] No new paid AWS service, and nothing on the "never create" list
- [ ] Docs updated if behaviour, config or setup changed

**Between phases:** write the next phase's plan from the design, using what the previous phase taught (real latency, real costs, which companies use which platform).
