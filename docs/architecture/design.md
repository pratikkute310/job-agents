# Job Agents: final design (v3)

Date: 2026-12-07 · Status: **approved** (v3) · Type: side project, for personal use and the resume

---

## 0. One-page summary

**What:** a multi-agent job-search assistant.
- It spots new IT jobs in Pune / Bangalore / Hyderabad and **alerts your phone within minutes**.
- It picks the right one of your 3 resumes and tailors it without inventing anything.
- It drafts referral messages and emails to the right people.
- It acts only after your one-tap approval.

**How:** Python agents built with **LangGraph + LangChain**, **RAG** on Postgres/pgvector, **Claude** models, an **MCP** server, and **LangSmith** evals. It runs on **AWS serverless** (Lambda, SQS, EventBridge, DynamoDB, S3), set up with **Terraform** and deployed by **GitHub Actions**. A small PC worker does anything that needs your LinkedIn or Naukri login.

**Cost:** about **₹1,000–1,700 a month** (balanced), or about **₹350–600** (cheapest). Almost all of it is AI usage. AWS stays inside its permanent free allowances, and new-account credits cover even that for the first months.

**Time:** about 7–8 weeks part-time for the core. Browser auto-apply/invite is an optional extra 2 weeks.

**Why this stack:** it matches what 2026 AI-engineering job posts ask for (§12). Agents, RAG, evals, MCP, cloud, CI/CD and observability come up again and again; Kubernetes and GPUs don't for this kind of role. The stack also costs almost nothing when idle.

---

## 1. Goals, non-goals

| Goal | Target |
|---|---|
| **Instant alerts** | your top ~150 target companies: phone alert ≤ 5 min after posting · all ~1,000 companies: ≤ 30–60 min · LinkedIn/Naukri: ≤ 15 min, best effort (§3) |
| Match quality | ≥ 80% agreement with your own apply/skip on a labelled set |
| Honesty | 0 invented facts in tailored resumes (verifier + eval) |
| Speed | tailored resume + drafts ready ≤ 2 min after you tap **Tailor** |
| Cost | ≤ $20/month, enforced by a hard spending cap in code |
| Resume proof | public repo, live demo with fake data, measured numbers, eval results |

**Non-goals (dropped on purpose to save money and complexity):**
- **Kubernetes in production** (EKS alone is $73/month).
- **Self-hosted GPU models** (they cost more than all the Claude usage). Open models are only tested locally with Ollama.
- **Kafka / Redis / Prometheus / Argo CD:** AWS-managed equivalents are free at this size.
- **Multi-user SaaS.**
- **Solving CAPTCHAs or other anti-bot tricks.**
- **Collecting personal emails or phone numbers.**

---

## 2. Architecture

```mermaid
flowchart LR
  subgraph AWS["AWS ap-south-1 (Mumbai) — serverless, pay only when work happens"]
    EB[EventBridge Scheduler<br/>every 2 / 15 / 30 min] --> DISP[Dispatcher λ]
    DISP -->|company batches| Q1[[SQS: scan]]
    Q1 --> SCAN[Scanner λ<br/>async httpx, ATS feeds]
    SCAN <--> DDB[(DynamoDB<br/>seen-jobs · caps · idempotency)]
    SCAN -->|new job| Q2[[SQS: new-jobs]]
    Q2 --> FAST[Fast filter λ<br/>rules + embeddings, no LLM]
    FAST --> TG[Telegram push alert]
    FAST --> Q3[[SQS: agent-tasks]]
    Q3 --> AG[Agent runner λ<br/>LangGraph graphs]
    AG <--> PG[(Supabase Postgres + pgvector<br/>tracker · RAG · checkpoints · memory)]
    AG --> S3[(S3: resumes/PDFs)]
    API[API λ — FastAPI<br/>Function URL] <--> TG
    API <--> PG
    CF[CloudFront + S3<br/>Next.js dashboard] --> API
    COG[Cognito login] --- CF
    MCP[MCP server λ] --> PG
  end
  AG --> LLM[Claude API<br/>Haiku 5.5 · Sonnet 5.5]
  AG -. traces/evals .-> LS[LangSmith]
  GM[Gmail] -->|push via Google Pub/Sub| API
  API --> GM
  PCW[PC worker — Playwright<br/>your signed-in Chrome] <-->|HTTPS long-poll| API
  PCW --> LI[(LinkedIn · Naukri)]
```

**Design rules that keep it cheap and fast:**
- **No servers left running.** Every compute piece is a Lambda (ARM/Graviton, packaged as a container image in ECR) that runs only when there's work.
- **Lambdas sit outside any private network (VPC).** That avoids the ~$35/month NAT Gateway charge.
- **The busy, repetitive checks** ("have I seen this job?", daily caps, "already sent?") go to **DynamoDB**, which is free. Postgres is touched only when something new happens, which keeps it inside Supabase's free tier.
- **No AI on the scanning path.** Fetching job feeds is plain async HTTP, and AI is used only after a job passes the cheap filters.
- **Agents pause for free.** A LangGraph run waiting for your approval is saved in Postgres and the Lambda exits, so nothing is billed while it waits. Your tap on Telegram resumes it.
- **One DynamoDB item per company** holds a hash of its current job list plus the job ids. Each poll costs 1 read; only when the hash changes does the Scanner compare lists and send out the new jobs. That keeps lookups at ~1 per second, inside the free 25 read/write units.
- **Lambdas connect to Postgres through Supabase's pooler** (transaction mode). Prepared statements are turned off in psycopg (`prepare_threshold=None`), as that mode requires. This avoids running out of connections when many Lambdas run at once.
- **New AWS accounts may start with a low Lambda concurrency limit** (as low as 10). Throttling uses the SQS trigger's *maximum concurrency* setting, not reserved concurrency. Ask AWS for a quota increase on day one (it's free).

---

## 3. Instant job alerts

| Source | How it's watched | Expected alert delay |
|---|---|---|
| **Company career sites: your watchlist** (~150 companies you choose) | their hiring platform's JSON feed (Greenhouse, Lever, Ashby, SmartRecruiters, Workday, Eightfold, Oracle…) polled **every 2–5 min** | **≤ 5 min** |
| **Company career sites: everyone else** (~1,000 companies) | same feeds, every 30–60 min; custom HTML sites every 2–6 h | ≤ 30–60 min |
| **LinkedIn** | public job search, filtered to "past hour" and sorted newest, per city × keyword, every 10–15 min. Runs in the cloud if LinkedIn allows it, otherwise on the PC worker while your PC is on | ≤ 15 min, best effort |
| **Naukri** | public search sorted by date, every 10–15 min, from the PC worker | ≤ 15 min, best effort |
| **Backup** | LinkedIn/Naukri alert emails read from Gmail. LinkedIn only sends these daily or weekly, so this just catches anything missed | daily |

**Why company sites come first:** most product companies and GCCs post on their own hiring platform first, and LinkedIn/Naukri copies come later. Watching the source is often the earliest signal, it's public data, and it carries no account risk.

**The alert path** (seconds after detection):
1. **Fast filter**, with no AI: city, title keywords, experience, blocklist, then local-embedding similarity to your 3 resumes.
2. **Instant Telegram push:** `🆕 Backend Engineer · Acme · Pune · posted 3 min ago · fit ~78` with buttons **[Open] [Tailor] [Skip] [Watch company]**.
3. **Score update:** the Haiku score arrives a few seconds later and edits the same message with its reasons.
4. **Noise control:**
   - Only jobs above a fit cutoff ping you instantly; the rest go into a digest.
   - Quiet hours 23:00–07:00 IST collect alerts into a morning digest.
   - **[Skip]** and **[Watch company]** taps tune the filter over time.

**Polling cost check:** watchlist every 3 min + the rest every 30 min comes to about 30–60k Lambda runs and about 60–100k GB-seconds a month. That's well inside the free 1M requests and 400k GB-seconds.

---

## 4. Agents (LangGraph multi-agent)

| Agent | Job | Kind | Model |
|---|---|---|---|
| **Scout** | discovers companies, detects their hiring platform, polls sources, removes duplicates | plain async code; AI only for custom pages | Haiku 5.5 (fallback only) |
| **Matcher** | scores fit 0–100 with reasons, picks which of the 3 resumes to use | structured-output node | Haiku 5.5 |
| **Tailor ⇄ Verifier** | rewrites the resume from facts found by RAG; the Verifier rejects any claim not backed by your facts, and the loop stops after 2 rounds | reflection loop | Sonnet 5.5 (tailor), Haiku 5.5 (verify) |
| **Referral & Outreach** | finds 2–4 people (alumni > same team > same office > recruiter) through web search, finds or verifies a work email, drafts a note, follow-up and email | ReAct tool-calling agent, MCP tools | Haiku 5.5 (Sonnet if evals say so) |
| **Planner (supervisor)** | spends the daily caps on the best jobs and batches drafts for approval | supervisor graph | Haiku 5.5 |
| **Reply Monitor** | classifies recruiter replies, updates the tracker, pushes an alert | classifier node | Haiku 5.5 |
| **Applier** *(optional phase)* | fills Naukri / Easy Apply / Greenhouse forms on the PC worker and stops before Submit | browser automation | Haiku 5.5 |

**LangGraph and LangChain techniques used:**
- supervisor routing
- subgraphs
- ReAct tool agents
- a reflection loop
- `Send` fan-out (drafting for several contacts in parallel)
- `interrupt()` pauses for human approval
- a Postgres checkpointer (durable, resumable runs)
- LangGraph Store (long-term memory)
- `with_structured_output`
- `with_fallbacks`
- streaming
- **Agent Skills** (`SKILL.md` files loaded on demand)

**MCP:**
- *Server:* a **job-agents MCP server** (streamable HTTP on Lambda, plus a local stdio mode) exposes `search_jobs`, `get_job`, `pipeline_status`, `list_drafts`, `approve_draft`. You can ask Claude Desktop or Claude Code "what's new in Pune today?".
- *Client:* agents use MCP tools through `langchain-mcp-adapters`, for web search and the tracker.

---

## 5. RAG and memory

| Use | What's indexed | Retrieval |
|---|---|---|
| **Grounded tailoring** | fact bank: one chunk per real fact (role, project, metric, skill), each with an id | hybrid search (pgvector + Postgres full-text) → reranker → top facts. The Verifier checks the cited ids |
| **Company research** | public about / engineering-blog pages for jobs you tap **Tailor** on | hybrid search, filtered by company |
| **Style memory** | your approved/edited drafts, and which ones got replies | similarity search, used as few-shot examples |
| **Form-answer memory** | application questions you answered before | similarity search |

- **Models:** embeddings with `bge-small-en-v1.5` and reranking with a MiniLM cross-encoder, both through `fastembed` (CPU, runs inside Lambda, free).
- **RAG evals:** retrieval hit-rate@5, plus faithfulness (every claim is supported) using LangSmith evaluators.
- **Not RAG:** job descriptions and your resume; both are short enough to go into the prompt whole.

---

## 6. Models and AI cost

**Model choices:**
- Claude through the Anthropic API.
- **Haiku 5.5** ($0.10 / $0.50 per million tokens in / out) for nearly everything.
- **Sonnet 5.5** ($2 / $10) only for resume tailoring, which is where quality decides interviews.
- Opus 5.5 is available with a config change, but isn't needed.

**The model router** (LangChain `init_chat_model`):
- per-task model choice
- a timeout and fallback model
- structured outputs
- prompt caching of the stable instructions
- cost logging
- a **monthly hard cap**

**Open models:** the same router can point at **Ollama** on your PC. The planned bake-off tests Haiku against a local open model for scoring and keeps whichever passes the eval more cheaply. That makes a good interview story, and it costs ₹0.

| Task | Model | ~Volume/day | ~$/month |
|---|---|---|---|
| Score new jobs | Haiku 5.5 | 300 | 2–3 |
| Read custom career pages | Haiku 5.5 | 100 pages | ~0.5 |
| Tailor resume | Sonnet 5.5 | 10–15 | 9–14 |
| Verify, plan, classify replies | Haiku 5.5 | ~50 | < 1 |
| Referral notes + emails | Haiku 5.5 | 15 jobs × 4 drafts | ~0.5–1 (Sonnet: ~10) |
| **AI total** | | | **balanced ≈ $12–18 · all-Haiku ≈ $3–5** |

These are estimates; the dashboard shows the real cost per job, and the cap stops calls if it's reached.

---

## 7. Approvals and safety

| Action | Mode |
|---|---|
| Watch, score, alert, tailor, research, draft | automatic, 24/7 |
| Send a referral note, LinkedIn message or email | **one-tap approval** in Telegram (single or batch) |
| Submit an application *(optional phase)* | one-tap approval; optional auto-submit for fit ≥ 85 with a daily cap |

- **Approved text is locked** with a hash and sent exactly as approved. This also blocks prompt injection from job posts and web pages, because agents that read untrusted pages have no send tools.
- **Caps** (live in DynamoDB, configurable; actions only 09:00–20:00 IST with random gaps):

| Action | Cap |
|---|---|
| LinkedIn invites | 15/day, 80/week |
| LinkedIn messages | 25/day |
| New emails | 20/day |
| Same person | at most once per 30 days |

- **Logins:** the PC worker uses its own Chrome profile that you sign in to once. It never stores passwords or reads login codes; when a session expires, Telegram asks you to sign in again. It doesn't use stealth plugins and doesn't try to get past CAPTCHAs.
- **Platform terms:** automating LinkedIn or Naukri breaks their terms, and the risk is account restriction. Caps, human pace and approvals reduce the risk but don't remove it. The optional Applier phase carries the most risk.
- **Privacy:**
  - Personal data (resumes, fact bank, salary answers) is kept out of the public repo, in a private config + SSM Parameter Store.
  - Resume text is masked in LangSmith traces.
  - Contacts with no reply are deleted after 90 days.

---

## 8. Data

| Store | Holds | Why there |
|---|---|---|
| **Supabase Postgres + pgvector** (free: 500 MB, always on) | companies, matched jobs, documents, contacts, actions (audit log), replies, RAG chunks, LangGraph checkpoints + store | relational data + vectors + full-text search in one free database |
| **DynamoDB** (always free: 25 GB + 25 read/write units; use *provisioned* mode with small capacity, not on-demand) | per-company job snapshots (hash + job ids), caps counters, idempotency keys (auto-expire after 45 days), rate limits | high-frequency key lookups; keeps Postgres quiet |
| **S3** | tailored DOCX/PDF, nightly `pg_dump` backups | pennies; the PC worker gets files through short-lived signed URLs |

**Keeping inside 500 MB:**
- Unmatched jobs store only title, company, city and URL.
- Full job descriptions are kept only for jobs that pass the filter.
- Archived jobs are deleted after 30 days.
- Expected size is ~100–200 MB.

---

## 9. Deployment and DevOps

| Area | Choice |
|---|---|
| Infrastructure as code | **Terraform** (AWS provider): Lambdas, SQS + dead-letter queues, EventBridge schedules, DynamoDB, S3, CloudFront, Cognito, IAM, alarms, budgets. State in S3 with native locking |
| CI | **GitHub Actions:** `ruff`, `mypy`, `pytest`, connector contract tests (recorded responses), **LangSmith eval gate** on prompt/model changes, `terraform plan` |
| CD | on merge: build ARM container images → **ECR** → `terraform apply` → update the Lambda `staging` alias → smoke test → promote `prod` alias (manual approval). AWS login through **GitHub OIDC**, so there are no stored keys |
| Environments | **local** (Docker Compose: Postgres+pgvector, LocalStack optional, Ollama) · **staging** (Lambda alias + a second free Supabase project, **dry-run**: nothing is ever sent; Supabase pauses it after 7 idle days, and one click wakes it) · **prod** |
| Secrets | SSM Parameter Store (standard tier, free) |
| Observability | **LangSmith** (agent traces + evals; all writer runs traced, bulk runs sampled to stay ≤ 5k traces/month) · **CloudWatch** Logs (7-day retention) + ≤ 10 metrics (free) · **X-Ray / OpenTelemetry** (ADOT Lambda layer) for request tracing · alarms → SNS → Telegram |
| Reliability | dead-letter queues with a redrive button · idempotency keys on every outbound action · SQS trigger maximum concurrency as a simple rate limiter · retries with backoff · a weekly Gmail push-renewal schedule (Gmail push expires after 7 days) |
| Cost guard | AWS Budgets alerts at $5 and $10 · Cost Anomaly Detection · the AI spending cap in code |

**Interfaces:**
- **Telegram bot:** alerts, approvals, `/pause` kill switch.
- **Next.js dashboard:** static export on S3 + CloudFront, Cognito login. 3 screens: live job feed · draft review · stats (alert delay, funnel, cost/job).
- **MCP server.**
- **Demo mode:** the same dashboard on fake data at a public URL, for recruiters.

---

## 10. Monthly cost

| Item | Monthly |
|---|---|
| Lambda, SQS, EventBridge, DynamoDB, CloudFront, Cognito, X-Ray | $0 (permanent free allowances) |
| S3, ECR, CloudWatch extras | ~$0.5–2 |
| Supabase (2 free projects: prod + staging) | $0 |
| LangSmith Developer (5k traces) | $0 |
| GitHub + Actions (public repo), Telegram, Gmail API, Google Pub/Sub | $0 |
| Claude API | balanced $12–18 · cheapest $3–5 |
| Domain (optional) | ~$1 |
| **Total** | **balanced ≈ $14–21 (~₹1,200–1,800) · cheapest ≈ $4–8 (~₹350–700)** |

**First months:** new AWS accounts get $100 + up to $100 more in credits; check the AWS page for how long they last. Upgrade to the paid plan before month 6 so the account isn't closed; the permanent free allowances carry on.

**AWS charges to never turn on:**
- NAT Gateway
- load balancers
- EKS
- RDS
- unused public IPs
- Secrets Manager
- GPU instances

---

## 11. Roadmap (core ≈ 7–8 weeks part-time)

| Phase | Build | Done when |
|---|---|---|
| **1. Alerts live** (2 wks) | repo + Terraform + CI/CD, Scanner (5 feed platforms first), watchlist tiers, DynamoDB de-dup, fast filter, Telegram alerts, fact bank from your resumes | a real job posted at a watchlist company reaches your phone in ≤ 5 min, deployed via GitHub Actions |
| **2. Match + tailor** (2 wks) | Matcher, RAG (fact bank index, hybrid + rerank), Tailor ⇄ Verifier graph, DOCX/PDF, LangSmith datasets + eval gate | tap **Tailor** → verified PDF in < 2 min; matcher ≥ 80%, honesty eval at 0 invented facts |
| **3. People + approvals** (1.5 wks) | Referral & Outreach agent, email find/verify, Gmail send, approvals with interrupt/resume, Planner, LinkedIn/Naukri polling, MCP server | first referral asks + emails sent after approval; no duplicates |
| **4. Close the loop** (1.5 wks) | Gmail push → Reply Monitor, dashboard (3 screens + demo mode), X-Ray/OTel, alarms, cost tuning, Ollama bake-off | dashboard shows alert delay, funnel, cost/job; demo URL works |
| **5. Show it** (3 days) | README + architecture diagram, 2-min video, eval results table, blog/LinkedIn post | resume bullets backed by real numbers |
| *6. Optional: PC Applier* (2 wks) | Playwright invites, messages, Naukri/Easy Apply/Greenhouse fill, stop-before-submit | 10 approved applications, none over caps |

---

## 12. Why these technologies (2026 job-market check)

| What job posts ask for | Evidence (2026) | Where this project shows it |
|---|---|---|
| Python + LLMs | in all 12 of 12 sampled Indian AI JDs; ~55–63% of global AI-engineer postings | whole codebase, Claude API, structured outputs |
| **Agentic AI / agents** | the most-named AI skill in Indian GCC job ads in 2026; ~47–50% of AI-engineer postings | LangGraph multi-agent: supervisor, ReAct, reflection, human approval, durable runs |
| **RAG + vector DBs** | 11 of 12 Indian JDs; RAG mentions up 64% in GCC ads during 2026 | hybrid pgvector + full-text + reranker, grounded generation |
| **Evals** | 56% of 390 postings, ahead of PyTorch at 33% | LangSmith datasets, LLM-as-judge, CI eval gate, published results |
| **MCP** | share of GCC job ads doubled within 2026 | MCP server + MCP tools inside agents |
| LangChain / LangGraph | LangChain appears more often than LangGraph in India listings | both used, each where it fits |
| Cloud | ~55% of postings | AWS serverless + Terraform |
| Observability, CI/CD | ~40% and ~33% | LangSmith, X-Ray/OTel, CloudWatch; GitHub Actions + OIDC |
| Guardrails / safety | listed among core agentic skills | human approval, locked approved text, prompt-injection isolation, caps |

**Optional stretch, still near-free:**
- Fine-tune a small open model as a job-fit classifier on Kaggle/Colab free GPUs, and compare it with Haiku in the bake-off. That adds "fine-tuning (LoRA)".
- Route Claude through **Amazon Bedrock** with the same router, for the "Bedrock" keyword.

---

## 13. Resume bullet (fill X–W with your measured numbers)

> **Job Agents — multi-agent job-search assistant (Python, LangGraph, LangChain, RAG, MCP, AWS).** Built 6 cooperating agents with LangGraph (supervisor, ReAct tools, reflection loop, human-in-the-loop interrupts, durable checkpoints) on AWS serverless (Lambda, SQS, EventBridge, DynamoDB, S3) with Terraform and GitHub Actions CI/CD. Tracks **X** company career sites and alerts within **Y min** of posting. Hybrid RAG (pgvector + full-text + reranker) grounds resume tailoring, with 0 fabricated claims on a **Z**-job LangSmith eval suite gating every deploy. Exposed an MCP server for Claude Desktop. Runs 24/7 for **< ₹W/month** through model routing, prompt caching and scale-to-zero design.

---

## 14. Decisions

**Calls I made:**
- AWS serverless in Mumbai.
- Supabase for Postgres.
- Haiku 5.5 + Sonnet 5.5.
- Telegram for alerts and approvals.
- Next.js static dashboard.
- Terraform.
- Auto-apply moved to an optional last phase.

**Needs from you:**
1. **Your 3 resumes**, and which role each targets.
2. **About 150 watchlist companies** (or say "you pick" and I'll propose a list from your resumes).
3. **Form answers:** notice period, current/expected CTC, years of experience, college.
4. **Cheapest or balanced** model mode.

**Left to the builder:**
- Connector order after the first five.
- Search API for people-finding (free tier first).
- Email-verification provider.
- Dashboard look.
- Prompt and skill wording, tuned by evals.
