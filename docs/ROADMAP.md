# Roadmap

Spec: [architecture/design.md](architecture/design.md) (v4, §14). Dates are part-time targets.

| # | Milestone | You can use it when… | Target | State |
|---|---|---|---|---|
| M0 | Clean slate: remove AWS code, Postgres in Docker, migrations, settings, `jobagents` CLI, bot skeleton | `/status` answers on Telegram | Dec 9–11 | ✅ done: [PR #9](https://github.com/pratikkute310/job-agents/pull/9) |
| M1 | Find and score: prompt to filters, freehire, watched companies, de-dup, prefilter, scoring, saved searches, cost log and cap | `/find …` returns scored jobs on your phone | Dec 12–19 | ✅ done, in review: [plan](plans/v4-m0-m1-find-and-score.md), Tasks 6–14 |
| M2 | Resume: template from your file, fact bank, master refresh, tailor ⇄ verify, PDF, approval cards with pause and resume | each good job arrives with a tailored PDF | Dec 20–30 | plan written when M1 is merged |
| M3 | Apply: Greenhouse, Lever and Ashby adapters, answer bank, hand-over, screenshots, caps | tapping Approve submits the application | Dec 31–Jan 9 | later |
| M4 | People and outreach: people search, ranking, Hunter, drafts, style check, Gmail send, LinkedIn cards | referral emails go out after your tap | Jan 10–19 | later |
| M5 | Track and follow up: reply checks, classification, follow-ups, `/today` | replies show up on Telegram | Jan 20–25 | later |
| M6 | Show it: MCP server, eval results table, README with diagram, demo video; dashboard if time allows | the repo tells the story with real numbers | Jan 26–31 | later |
| M7 | Deploy: pick a host (a small VM or container suits Playwright and a long-running bot better than Lambda), Neon, secrets | it runs without your laptop | February | later |

Each milestone is one to three pull requests, merged in order, each leaving something you can use.

## What you provide, and when

| Milestone | You provide |
|---|---|
| M0 | A Telegram bot token and your chat id in `.env` ([guide](guides/telegram-bot.md)); Docker Desktop running |
| M1 | Claude access: `ant auth login`, or an Anthropic API key with a spend limit; ~30 jobs labelled good / maybe / bad for the scorer eval |
| M2 | Your original resume file (PDF or Word) in `config/local/resumes/`; a one-time check of `facts.yaml`; a LangSmith key |
| M3 | `answers.yaml` filled in (notice period, CTC, links, and so on) |
| M4 | A Brave Search API key; a Hunter account and API key; a Google Cloud project with a Gmail OAuth client |

## Before v4

v1–v3 (project setup, then instant alerts from 46 company career feeds on AWS Lambda) are in git history up to the `chore: remove the AWS-only v3 code` commit. Their connectors, ATS detection, prefilter and Telegram client carry on in v4; see design §11.
