# Job Agents v4: an AI agent that finds jobs, tailors your resume, applies and asks for referrals

Status: draft for approval · Date: 2026-12-08 · Replaces the product scope of [design.md](design.md) (v3)

## 1. What this is and why

A personal AI job-search agent for one person: a backend developer (Node.js and Java, 3.5 years) looking for roles in Pune, Bangalore, Hyderabad and Mumbai.

v3 watched a fixed list of 46 companies and sent instant alerts. That is too narrow: most good openings are at companies not on any hand-made list. v4 changes the idea. You describe the jobs you want in a prompt, and the agent:

1. finds matching openings anywhere,
2. scores how well you fit each one,
3. writes a resume tailored to that job, in your own resume template,
4. applies after you approve on Telegram,
5. finds people at that company who could refer you, and their work emails,
6. drafts a short, human-sounding referral message,
7. sends the email after you approve; LinkedIn notes are sent by you,
8. tracks every application, contact and reply.

ApplyFly (applyflyai.com) is the closest product: it finds roles, rewrites the resume per job, fills Greenhouse, Lever, Ashby and LinkedIn forms in "Supervisor" or "Autopilot" mode, and emails people who post hiring messages. v4 does the same for one user, with approval on every outbound action, and without automating LinkedIn.

It is also a portfolio project: it should show production-grade engineering (tests, CI, evals, typed code, observability) with Python, LangGraph, Claude, RAG-style grounding and Playwright.

Order of work: build everything and run it on the laptop first; deploy only at the end (see the project memory "build order: local first").

## 2. Goals, non-goals, anti-goals

**Goals**
- A prompt like "backend Node/Java roles, Pune or Bangalore, 3–5 years, product companies" returns scored, de-duplicated jobs on your phone within a few minutes.
- Saved prompts run by themselves twice a day.
- Every tailored resume uses only facts from your real resume (zero invented experience), in your own template, as a PDF.
- Greenhouse, Lever and Ashby applications are filled and submitted by the agent after one tap.
- For each approved job, 2–3 people who could refer you are found, with a verified work email where possible.
- Referral emails go out from your Gmail after one tap; LinkedIn notes arrive ready to paste.
- **Headline success measure:** about 10 minutes a day on Telegram is enough to send 5 tailored applications and 5 referral asks.

**Non-goals**
- Automating LinkedIn in any way: no logged-in scraping, connection requests, messages or Easy Apply.
- Auto-applying on LinkedIn, Naukri, Workday or company-specific portals. For those the agent sends you the link and the files.
- Solving CAPTCHAs or getting past bot protection.
- A product for other people (freehire's free API is licensed for personal, non-commercial use).
- Deployment, until the last milestone.
- Instant (≤ 5 minute) alerts. v3's alert pipeline is retired; watched companies become one more job source.

**Anti-goals** (failure even if everything "works")
- Anything that gets your LinkedIn or Gmail account restricted.
- Anything sent or submitted that you did not approve, or that differs from what you approved.
- A resume or message that claims experience you don't have.
- Contacting the same person repeatedly, or many people at one company at once.
- AI-sounding messages that embarrass you.
- Personal data (resume, contact details, salary answers, tokens) in the public repo.
- Running costs creeping past the monthly cap.

## 3. Constraints

- **Cost: near-free.** Free tiers everywhere except Claude. Claude spend has a monthly hard cap in code (default $20) on top of a spend limit set in the Anthropic Console.
- **Platform:** Windows 11 laptop, PowerShell, Python 3.12 with uv, Docker Desktop (installed), Node 24 (installed).
- **One user,** one Telegram chat, one Gmail account. All times are India time (Asia/Kolkata).
- **Secrets** live only in the git-ignored `.env` and `local_cache/`. Personal data lives only in the git-ignored `config/local/`. Nothing personal is committed.
- **No personal data in third-party requests** beyond what the action needs: search queries carry company and role words, Hunter gets a person's name and company domain, freehire gets a generic `User-Agent` (`job-agents/0.x`, no name or repo URL).
- **freehire terms:** keyless use is personal and non-commercial, 300 requests a minute per IP.
- **Hunter free plan:** 50 credits a month (finding an email costs 1 credit, verifying costs 0.5), which is about 30–40 verified emails a month. **Decision: stay on the free plan.** Credits go to the best jobs; other contacts get a LinkedIn note card. Upgrading later (Starter: 2,000 credits a month) changes only a setting.
- **Brave Search API:** pay-as-you-go at about $5 per 1,000 queries, with up to $20 of free usage a month (about 4,000 queries).
- **Repo conventions stay:** TDD, `uv run poe check` (ruff, ruff format, mypy --strict, import-linter layers, pytest), Conventional Commits, one PR per step, PR merged only when you say so.

## 4. Approaches considered

**How to build it** (picked: A)

| | Approach | Trade-off |
|---|---|---|
| **A** | **Python + LangGraph on this repo** | Keeps the connectors, parsing, Telegram client, tests and CI. LangGraph can pause a job for days waiting for approval and resume exactly where it stopped. Adds Python/LangGraph/Playwright to a Node/Java resume. You work in your second language. |
| B | TypeScript/Node, fresh repo | Your strongest language, Playwright is native. Throws away ~180 tests of working code; your resume already shows TypeScript agents. |
| C | Claude Managed Agents | Least code, Anthropic hosts the loop. Beta, bills hosted runtime on top of tokens, browser work must still run on the laptop, shows less engineering. |

**How hands-off it is** (picked: approve each)

| | Mode | Trade-off |
|---|---|---|
| **A** | **Approve each** application and email on Telegram; LinkedIn notes sent by you | Safe, still mostly automatic; costs a tap per action. |
| B | Autopilot for forms and email with daily caps | Faster; a bad resume or wrong address goes out unseen. |
| C | Full automation including LinkedIn via your browser | Closest to ApplyFly; highest ban risk, breaks when LinkedIn changes pages. |

## 5. The daily flow (agreed)

1. **Find.** You send `/find <prompt>` in Telegram. The agent turns the prompt into search filters, searches freehire plus the watched companies' job boards, drops duplicates and jobs older than 7 days. You can save a prompt with `/save`; saved prompts run at 09:00 and 18:00 IST.
2. **Score.** Each job gets a 0–100 fit score against your resume with short reasons, plus a keyword coverage figure ("covers 18 of 22 keywords"). Below 70 is dropped. The scorer also picks which base resume fits (Node.js or Java).
3. **Tailor.** The agent writes a tailored resume PDF in your template from your real facts only. To keep cost in check it does this automatically for the 5 best new jobs a day (configurable); every other job that passed is in the results list with a **Tailor** button. A short cover letter is written only when the application form asks for one.
4. **Approve.** One Telegram card per job:
   ```
   🟢 Backend Engineer · Razorpay · Bangalore   fit 84 · 18/22 keywords
   Why: Node + AWS Lambda, payments microservices
   📄 resume-razorpay.pdf · 3 form answers ▸
   [Approve & apply]  [Skip]
   ```
   Replying to a card with text ("shorter summary", "mention Kafka") revises it and sends a new card.
5. **Apply.** On approval the agent fills and submits Greenhouse, Lever and Ashby forms. Anything else, or anything unexpected, becomes "apply yourself": the card gets the link and the files.
6. **Find referrers.** For each approved job: 2–3 people at that company found through public web search, ranked, with work emails from Hunter where the budget allows.
7. **Reach out.** A short referral email and a LinkedIn note per person, in a natural voice. The email is sent from your Gmail after you tap Approve; the LinkedIn note is a card with the profile link for you to send yourself. One follow-up email after 5 days with no reply, also approved by you.
8. **Track.** Every job, application, person, message and reply is stored. `/status` and `/today` show the pipeline; a web dashboard comes later.

**Daily limits:** at most 15 applications and 10 emails a day. On Hunter's free plan, new email addresses run at about one a day, so in practice most contacts get a LinkedIn note card and emails go to the best jobs.

## 6. Architecture

### 6.1 How it runs

One command on the laptop, `uv run jobagents run`, starts one Python process with three parts:

- **Telegram bot** (long polling, no webhook needed): commands and button taps.
- **Scheduler** (APScheduler): saved searches at 09:00 and 18:00 IST, reply check every 15 minutes, follow-up check daily at 10:00.
- **Worker:** runs the LangGraph graphs.

Postgres 17 with pgvector runs in Docker (`docker compose up -d`). A CLI also exposes each step for testing and debugging (`jobagents find "<prompt>"`, `jobagents tailor <job-id>`, `jobagents apply <job-id> --dry-run`).

```
 Telegram ⇄ bot ─┐                     ┌─ freehire API, ATS connectors
 Scheduler ──────┼─► LangGraph graphs ─┼─ Claude (Haiku 5.5 / Sonnet 5.5)
                 │   (search, job,     ├─ Playwright (forms, PDF render)
 CLI ────────────┘    outreach)        ├─ Brave Search, Hunter
                          │            └─ Gmail API
                     Postgres + pgvector (jobs, people, drafts, approvals,
                                          LangGraph checkpoints, cost log)
```

### 6.2 The graphs

LangGraph orchestrates; each node calls Claude through the official Anthropic Python SDK (not LangChain chat wrappers) with structured outputs (`client.messages.parse`). Graph state is saved by the LangGraph Postgres checkpointer, so a graph paused for approval survives restarts. An approval tap resumes the graph with the decision (`interrupt()` / `Command(resume=…)`).

1. **Search graph** (per `/find` or saved search): prompt → filters → fetch (freehire + watched companies) → resolve real apply URL and detect the ATS → de-duplicate → rule and embedding prefilter → LLM score → store → send the results as one list message (top 10, each with a **Tailor** button) → start the job graph for the day's top 5.
2. **Job graph** (per job: the day's top 5 automatically, any other on a **Tailor** tap): tailor ⇄ verify (max 2 rounds) → render PDF → read the application form and draft answers → **approval card (pause)** → apply or hand to you → start the outreach graph.
3. **Outreach graph** (per approved job): find people → rank → find and verify emails within budget → draft email and LinkedIn note → style check → **approval card per email (pause)** → send in the sending window → schedule the follow-up.

### 6.3 Job state

`found → scored → (dropped | shortlisted) → tailored → awaiting_approval → (skipped | applying) → (applied | needs_you | failed)`.

Outreach state: `drafted → awaiting_approval → (skipped | queued) → sent → (replied | follow_up_due → follow_up_sent → closed)`.

## 7. Components

### 7.1 Search

- **Prompt to filters:** Haiku 5.5 turns the prompt into a typed filter object: role keywords, skills, cities, countries, experience range, work mode, posted within N days, company type, exclusions. The bot echoes the filters back ("Searching: Node.js, Java · Pune, Bengaluru · 2–6 yrs · last 7 days") so you can correct them.
- **freehire:** `GET https://freehire.me/api/v1/jobs/search` with facet filters (`cities`, `skills`, `experience_years_min/max`, `posted_within_days`, …). Notes from testing:
  - city and country filters are one OR-group, so name only cities to stay in those cities;
  - an unknown parameter is silently ignored and reported in `meta.ignored_params`, so the client must fail loudly when that key appears;
  - `apply_url` is a freehire redirect; following it gives the employer's real page (tested: 302 to the original job page);
  - skill and city values must be canonical: resolve them with `/jobs/facets` and `/geo/cities` before searching.
- **Watched companies:** the existing Greenhouse, Lever, Ashby, SmartRecruiters and Workday connectors scan `config/local/companies.csv` with each saved search.
- **De-duplication:** by canonical apply URL (after the redirect), then by company + normalised title + city. Job descriptions are stored once.
- **Prefilter (free, local):** the existing rules (location, title excludes, experience gap) and bge-small embedding similarity against your resumes, to cut the list before any paid LLM call.

### 7.2 Scoring

Haiku 5.5 (low effort) scores each remaining job 0–100 with 2–3 reasons, the best base resume, and must-have skills you lack. A deterministic keyword coverage figure is computed from the job's skills against your fact bank. Jobs under 70 are dropped. Thresholds live in `profile.yaml`.

### 7.3 Resume

- **Template:** your original resume file (PDF or Word, which you add to `config/local/resumes/`) is rebuilt once as an HTML/CSS template with Jinja2. Playwright's Chromium renders it to PDF. The PDF must be text-based, with standard section names, and its text must extract in reading order (checked with pypdf). If the original is two-column and extracts badly, the template keeps the look but fixes the reading order.
- **Contact details** (name, phone, email, LinkedIn, GitHub) live in `config/local/profile.yaml` and are inserted at render time. They never go into an LLM prompt or a trace.
- **Fact bank:** your resumes are split once into small facts with ids (`config/local/facts.yaml`: text, skills, numbers, employer, dates). You review this file once. At ~60 facts it fits in one cached prompt, so no retrieval system is needed for it.
- **New master resume:** a one-time "refresh" run rewrites your base resume (better bullets, ATS keywords) from the facts, in the same template, for your approval.
- **Tailor ⇄ verify:** Sonnet 5.5 picks and rewrites bullets for the job, citing fact ids for every claim. Haiku 5.5 verifies each bullet against its cited facts; numbers must match exactly; unsupported claims are rejected and sent back once more (max 2 rounds), then removed.

### 7.4 Approvals

- One card per job and one per email; button taps carry an approval id, so a double tap does nothing twice.
- An email card shows the person (name, title, profile link), the address and Hunter's confidence, the subject, the full text and the attachment.
- The bot answers only the configured chat id and ignores every other chat.
- What you approve is locked: the stored PDF, form answers and email text are hashed at approval, and the sender checks the hash before acting. Edits create a new card.
- Nodes that read untrusted text (job descriptions, search results, emails) have no tools that send or submit; sending is plain code that runs only after an approval. Text in a job post cannot trigger an action.
- Cards for jobs that close before you answer are expired.

### 7.5 Applying

- Playwright drives its own Chromium profile in `local_cache/browser/`. No stealth plugins.
- Adapters for **Greenhouse, Lever and Ashby** only. Each adapter opens the form, lists its fields, fills them, uploads the PDF and submits.
- **Answer bank:** `config/local/answers.yaml` holds your fixed answers (notice period, current and expected CTC, work authorisation, relocation, links, diversity questions as "prefer not to say" where offered). Sonnet 5.5 drafts answers to free-text questions from your facts; they appear on the approval card.
- **Stop and hand over** (card: "apply yourself", with link and files) on: a CAPTCHA or bot check, a login or account wall, a required field with no answer, a validation error, an unknown ATS, or a page layout the adapter doesn't recognise. Never submit with a required field guessed.
- Screenshots before submit and after submit are saved with the application.
- `--dry-run` does everything except the final click.

### 7.6 Finding referrers

- **Search:** Brave Search API queries such as `site:linkedin.com/in "<company>" "engineering manager" <city>`. Name, title and company are read from the result title and snippet only. No LinkedIn login, and no visiting profile pages.
- **Ranking:** shares a past employer or college with you > engineering manager or senior engineer in the matching team > same city > recruiter. Keep the top 2–3.
- **Limits:** at most 3 people per company per 30 days; never the same person twice in 30 days.
- **Email:** company domain from the apply URL or a Hunter lookup, then Hunter's email finder; verify when the finder's confidence is low. Send only to addresses Hunter marks valid. No email means a LinkedIn note only.
- **Credit budget (free plan, 50 a month):** spread evenly over the month, so roughly 1–2 credits a day, always on the highest-scoring approved jobs, one person per job (the best-ranked); the other people on that job get LinkedIn cards. Used and remaining credits are read from Hunter's account endpoint and shown in `/caps`. The monthly credit budget is a setting, so a paid plan needs no code change.
- **Later:** "we're hiring" LinkedIn posts found through the same public search, with the post's author as a contact.

### 7.7 Writing messages

- Sonnet 5.5 drafts, per person: a referral email (subject plus at most ~120 words, the job link, two concrete reasons from your facts, one clear ask, tailored resume attached) and a LinkedIn note (at most 300 characters) plus a longer message to send once they accept. Free LinkedIn accounts get only a few personalised invite notes a month, so the card offers both.
- **Natural voice:** a short style guide we write (`prompts/style.md`), covering the same AI tells as the humanizer skill (no "I hope this finds you well", no not-X-but-Y, no triads, no dashes everywhere, no hype words). After drafting, Haiku 5.5 flags any tells and the draft is rewritten once.
- **Sending:** Gmail API (OAuth, send and read scopes only) from your account. Sends happen only 09:30–19:00 IST on weekdays; approvals outside that window are queued. Each send has an idempotency key.
- **Follow-up:** one, 5 days later, only if nobody replied, approved like any other email.

### 7.8 Replies and tracking

- Every 15 minutes the Gmail API is checked for replies on threads the agent started. Haiku 5.5 classifies each reply (referred, interested, not now, no, bounce), updates the tracker, cancels follow-ups and pings you on Telegram. A bounce marks the address invalid.
- `/status` (pipeline counts), `/today` (what needs you), `/pause` and `/resume`, `/caps`.

### 7.9 Caps, spend and safety

| Limit | Default |
|---|---|
| Applications | 15 a day |
| Emails (new + follow-ups) | 10 a day; new addresses limited by Hunter's 50 free credits a month |
| LinkedIn note cards | 10 a day |
| Same person | once per 30 days |
| People per company | 3 per 30 days |
| Claude spend | $20 a month hard cap; work stops and you're told |

Caps are counted in Postgres and checked right before each action. Every Claude call logs tokens and cost from the API's usage fields.

## 8. Models and cost

| Task | Model | Notes |
|---|---|---|
| Prompt to filters, scoring, verifying, style check, reply classification | Claude Haiku 5.5 (`claude-haiku-5-5`) | $0.10 / $0.50 per million input / output tokens; effort `low` for scoring |
| Tailoring, form answers, emails and notes | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | $2 / $10 per million; effort `medium`; opts in to server-side refusal fallback |

- The fact bank and instructions sit in a cached prompt prefix, so repeated calls cost much less.
- Thinking is on by default on both models; length is controlled in the prompt and with effort.
- Estimated Claude cost: about $10–15 a month at normal use (5 applications and 5 emails a day); about $33 a month at the full daily caps. If that's too much, Haiku 5.5 can do the writing too (about $2 a month), compared on the eval set first.
- Other services: freehire free; Brave within its free monthly usage; Hunter free plan; Gmail API free; LangSmith free developer tier; Postgres local.

## 9. Data

Postgres tables (SQLAlchemy 2.0 models with Alembic migrations):

- `search` (prompt, filters, saved, schedule)
- `company` (name, domain, ATS, board, watched)
- `job` (source, external ids, apply URL, ATS, title, company, city, description, posted_at, embedding, status)
- `score` (job, score, reasons, base resume, keyword coverage, model, cost)
- `resume_version` (job or master, facts used, file path, hash)
- `application` (job, ATS, answers, status, screenshots, submitted_at, error)
- `person` (name, title, company, profile URL, email, email status, source, last contacted)
- `message` (person, job, channel, kind, text, hash, status, Gmail thread id, sent_at, follow-up due)
- `approval` (kind, subject id, hash, Telegram message id, decision, decided_at)
- `llm_call` (task, model, input/output/cached tokens, cost, at)
- LangGraph checkpoint tables (created by the checkpointer)

Files: PDFs and screenshots under `local_cache/` (git-ignored), referenced by path.

Retention: people who never replied are deleted after 90 days.

## 10. Config and secrets

- `config/local/profile.yaml` (git-ignored): contact details, target cities, thresholds, caps, saved searches.
- `config/local/facts.yaml`, `config/local/answers.yaml`, `config/local/resumes/` (your original file and the two text versions), `config/local/companies.csv`.
- `.env` (git-ignored): `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `BRAVE_API_KEY`, `HUNTER_API_KEY`, `LANGSMITH_API_KEY`, `DATABASE_URL`. Claude credentials come from `ant auth login` or `ANTHROPIC_API_KEY`.
- `local_cache/` (git-ignored): Gmail OAuth token, browser profile, PDFs, screenshots.
- `config/examples/` (committed) keeps a fake example of every local file.
- LangSmith traces never contain contact details (they're never in prompts); tracing can be switched off with one setting.

## 11. What happens to the current code

**Kept and reused:** `domain` (models, location, text parsing, profile, extended for v4), `core/settings`, the connectors and ATS detection, the prefilter (`alerts/fastfilter`, moves to the search package), `ml/embeddings`, the Telegram client and message formatting, tests and CI.

**Removed** (git history keeps them; the deploy target will be decided again at the end): Lambda handlers, DynamoDB stores, `integrations/aws`, the SQS dispatcher, `localrun` (replaced by `jobagents run`), Terraform under `infra/`, the AWS guides and runbooks, and the `moto`/`boto3` dependencies.

**PR #8** (`feat/local-run`): two pieces are carried into the first v4 branch, the Workday fix (skip postings without a link or title) and `TelegramClient.get_updates` for long polling; the PR itself is closed unmerged, since `jobagents run` replaces its runner. Closing it needs your OK.

**Docs:** this file becomes `design.md`; v3 is removed. ADRs 0001–0003 are marked superseded; 0004 (Telegram) stays. New ADRs: open job search through freehire; approve-each with user-sent LinkedIn; local-first single process with Postgres; LangGraph with the Anthropic SDK.

**Layers** (import-linter, top to bottom):

1. `jobagents.app` (CLI, process wiring)
2. `jobagents.bot` | `jobagents.scheduler`
3. `jobagents.graphs` (LangGraph graphs)
4. `jobagents.search` | `jobagents.resume` | `jobagents.apply` | `jobagents.people` | `jobagents.outreach`
5. `jobagents.storage` | `jobagents.llm` | `jobagents.ml`
6. `jobagents.integrations` (freehire, ATS connectors, Brave, Hunter, Gmail, Telegram, browser)
7. `jobagents.domain` | `jobagents.core`

## 12. Open questions

None. Hunter: stay on the free plan (decided 2026-12-08, see §3 and §7.6).

## 13. Testing and evals

- TDD as today. Unit tests use fakes for Claude, Gmail, Hunter, Brave and Telegram; HTTP clients are tested with respx.
- Storage and graph tests run against real Postgres (Docker locally, a service container in GitHub Actions).
- Playwright adapters are tested against saved copies of real Greenhouse, Lever and Ashby forms served locally. Tests never submit to a real form.
- **Evals** (LangSmith datasets, run before any prompt or model change):
  - scorer agrees with your good/maybe/bad labels on ~30 real jobs at least 80% of the time;
  - zero invented facts across 20 tailored resumes;
  - style check: drafts free of the listed AI tells, plus your read of 10 samples;
  - applier dry-runs succeed on 10 live postings per ATS.
- `--dry-run` everywhere: the full pipeline runs, nothing is submitted or sent.

## 14. Milestones

Each milestone is one to three PRs and leaves something you can use. Rough part-time targets:

| # | Milestone | You can use it when… | Target |
|---|---|---|---|
| M0 | Clean slate: remove AWS code, Postgres in Docker, migrations, settings, `jobagents` CLI, bot skeleton | `/status` answers on Telegram | Dec 9–11 |
| M1 | Find and score: prompt to filters, freehire, watched companies, de-dup, prefilter, scoring, saved searches, cost log and cap | `/find …` returns scored jobs on your phone | Dec 12–19 |
| M2 | Resume: template from your file, fact bank, master refresh, tailor ⇄ verify, PDF, approval cards with pause and resume | each good job arrives with a tailored PDF | Dec 20–30 |
| M3 | Apply: Greenhouse, Lever and Ashby adapters, answer bank, hand-over, screenshots, caps | tapping Approve submits the application | Dec 31–Jan 9 |
| M4 | People and outreach: people search, ranking, Hunter, drafts, style check, Gmail send, LinkedIn cards | referral emails go out after your tap | Jan 10–19 |
| M5 | Track and follow up: reply checks, classification, follow-ups, `/today` | replies show up on Telegram | Jan 20–25 |
| M6 | Show it: MCP server, eval results table, README with diagram, demo video; dashboard if time allows | the repo tells the story with real numbers | Jan 26–31 |
| M7 | Deploy: pick a host (Playwright and a long-running bot suit a small VM or container better than Lambda), Neon, secrets | it runs without your laptop | February |

**What you'll need to provide, and when**

| Milestone | You provide |
|---|---|
| M1 | An Anthropic API key with a spend limit (or `ant auth login`); ~30 jobs labelled good / maybe / bad for the scorer eval |
| M2 | Your original resume file (PDF or Word) in `config/local/resumes/`; a one-time check of `facts.yaml`; a LangSmith key |
| M3 | `answers.yaml` filled in (notice period, CTC, links, and so on) |
| M4 | A Brave Search API key; a Hunter account and API key; a Google Cloud project with a Gmail OAuth client |

## 15. Risks

| Risk | Mitigation |
|---|---|
| freehire changes or limits its free API | Watched-company connectors still work; the client is behind an interface so another source can be added |
| ATS forms change and adapters break | Hand over to you instead of failing silently; fixture tests updated from fresh copies |
| Hunter free credits run out | Budget spread over the month, best jobs first, LinkedIn notes as fallback; upgrade is a setting |
| Search results give wrong people (left the company, wrong team) | Ranking prefers recent-looking titles; you see every person before anything is sent |
| Cold emails land in spam or bounce | Low daily volume, only valid addresses, plain text plus one attachment, bounces tracked |
| Gmail OAuth refresh tokens expire after 7 days while the Google Cloud app is in "Testing" status | Publish the app for personal use (shows an "unverified app" screen once), or re-authorise; the builder confirms the current rule |
| Claude cost creep | Prefilter before LLM calls, prompt caching, monthly hard cap, cost per application tracked |
| Prompt injection in job posts or emails | Readers have no send tools; approval hash lock |

## 16. Left to the builder

- Exact Postgres schema details, indexes and Alembic setup.
- How an adapter reads form questions before filling (public ATS APIs, the page itself, or both).
- How the company email domain is found when the apply URL is on an ATS domain.
- Exact Brave query templates and the result parser.
- Telegram card layout details within the agreed content.
- Whether watched companies scan more often than saved searches.
- Retry and back-off rules for each external service.

## 17. Decisions log

| Decision | By |
|---|---|
| Prompt-driven search across all sources instead of a fixed company list | you |
| Approve each application and email on Telegram; LinkedIn notes sent by you | you |
| Python + LangGraph on this repo | you |
| The 8-step flow, 70 fit threshold, 7-day freshness, twice-daily saved searches, 15 apps / 10 emails a day, one follow-up after 5 days | you (my proposals, accepted) |
| Hunter stays on the free plan (about 30–40 emails a month) | you |
| Haiku 5.5 for scoring and checks, Sonnet 5.5 for writing | earlier design, kept |
| Anthropic SDK inside LangGraph nodes, no LangChain chat wrappers | my call |
| No retrieval system for the fact bank; pgvector for job embeddings only | my call |
| Postgres + pgvector in Docker, SQLAlchemy 2.0 + Alembic | my call |
| HTML/CSS template rendered by Playwright for the resume PDF | my call |
| Gmail API (narrow OAuth scopes) instead of an app password | my call |
| Remove AWS-only code now; close PR #8 after carrying its Workday fix | my call, needs your OK |
| Claude monthly hard cap $20 | my call |
| Auto-tailor only the 5 best new jobs a day; the rest on a tap | my call (keeps Claude cost near the estimate) |
| Contact details never in prompts or traces | my call |
