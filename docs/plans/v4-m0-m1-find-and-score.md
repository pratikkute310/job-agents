# v4 M0 + M1: clean slate, then find and score — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the AWS-first v3 code, stand up the local v4 skeleton (Postgres, settings, CLI, Telegram bot), then make `/find <prompt>` on Telegram return scored, de-duplicated jobs from freehire and the watched companies, with saved searches running twice a day.

**Architecture:** One local Python process (`uv run jobagents run`): an async Telegram long-polling bot, an APScheduler for saved searches, and a LangGraph search pipeline (parse prompt → fetch → store and de-duplicate → prefilter → resolve links → score). Postgres 17 + pgvector in Docker holds jobs, scores, searches and the Claude cost log. Claude Haiku 5.5 is called through the Anthropic SDK's `messages.parse` with structured output.

**Tech Stack:** Python 3.12, uv, httpx, pydantic v2, pydantic-settings, SQLAlchemy 2.0 (async) + psycopg 3 + Alembic + pgvector, LangGraph, anthropic, APScheduler 3.x, fastembed (bge-small), pytest + respx, ruff, mypy --strict, import-linter.

**Spec:** [docs/architecture/design-v4.md](../architecture/design-v4.md) (approved 2026-12-08); after Task 5 it lives at `docs/architecture/design.md`.

## Global Constraints

- `uv run poe check` (ruff, ruff format --check, mypy --strict on `src`, lint-imports, pytest) passes at the end of every task.
- TDD: each behaviour's test is written and seen failing before the code.
- Conventional Commits; every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- All times are India time: `Asia/Kolkata`.
- Models: `claude-haiku-5-5` ($0.10 / $0.50 per million input / output tokens) for prompt-to-filters and scoring, effort `low`. No LangChain chat wrappers: the Anthropic SDK's `messages.parse(..., output_format=Model)`.
- Claude spend has a monthly hard cap in code, default **$20**; work stops and the user is told.
- Fit threshold **70**; freshness **7 days**; saved searches at **09:00 and 18:00 IST**.
- freehire: keyless, personal use, 300 requests a minute per IP; `User-Agent: job-agents/0.1` with no name or repo URL; an unknown parameter is ignored and reported in `meta.ignored_params`, so the client must never treat such a response as a result.
- Contact details never go into an LLM prompt. Secrets only in the git-ignored `.env`; personal data only in the git-ignored `config/local/`.
- The bot answers only the configured chat id and ignores every other chat.
- Windows: psycopg's async mode cannot run on the default `ProactorEventLoop`; the process and the test suite run on a `SelectorEventLoop`.
- Postgres for tests: `TEST_DATABASE_URL`, default `postgresql+psycopg://jobagents:jobagents@localhost:5433/jobagents_test`. A test that needs it fails with "Postgres isn't running: docker compose up -d db" when it can't connect.

## Review Focus

1. **freehire ignoring a parameter** (misspelled facet, unknown skill value) would return the whole 9M-job catalogue as if it matched — the client must raise, the source must retry without the ignored values. Test: Task 7.
2. **The same job from freehire and from a watched company's board** (redirect link vs real link) must be stored and shown once. Test: Task 12.
3. **Budget reached in the middle of a search:** scoring stops, the jobs already scored are still sent, with a note saying how many weren't scored. Test: Task 12.
4. **A message that isn't a job search** ("hi", "thanks") must get a "tell me what jobs you want" reply, never a search of everything. Test: Tasks 11 and 13.
5. **Titles with `<`, `&`, quotes, or many results:** the Telegram message is HTML-escaped and stays under 4,096 characters. Test: Task 13.

---

## File map

```
src/jobagents/
  app/            cli.py (entry point) · wiring.py (build everything) · runner.py (bot + scheduler) · scheduler.py
  bot/            bot.py (commands) · polling.py (long-poll loop) · formatting.py (messages)
  graphs/         search.py (LangGraph search pipeline)
  search/         prefilter.py · prompt.py · scoring.py · sources.py
  llm/            models.py (ids, prices) · client.py (Llm protocol, AnthropicLlm, budget)
  storage/        db.py · tables.py · jobs.py · searches.py · llm_calls.py · config.py · migrations/
  ml/             embeddings.py (unchanged)
  integrations/   telegram.py (async) · freehire.py · ats/ (connectors + detect, moved from ingestion/)
  domain/         models.py · search.py · scoring.py · llm.py · urls.py · profile.py · location.py · textparse.py
  core/           settings.py · envfile.py
docker-compose.yml · docker/initdb/01-test-db.sql
```

Layers (top imports bottom, never the reverse; `|` = siblings):

```
jobagents.app
jobagents.bot
jobagents.graphs
jobagents.search
jobagents.llm
jobagents.storage | jobagents.ml
jobagents.integrations
jobagents.domain | jobagents.core
```

Plan decision: the scheduler lives in `app/` (it needs both the bot's formatting and the graphs), and `llm` sits above `storage` (it records its own cost). Later milestones add `resume | apply | people | outreach` beside `search`.

---

# M0 — Clean slate

### Task 1: Remove the AWS-only code and carry over PR #8's fixes

**Files:**
- Delete: `src/jobagents/handlers/`, `src/jobagents/agents/`, `src/jobagents/rag/`, `src/jobagents/mcp_server/`, `src/jobagents/alerts/formatting.py`, `src/jobagents/core/metrics.py`, `src/jobagents/integrations/aws.py`, `src/jobagents/ingestion/dispatch.py`, `src/jobagents/ingestion/scanner.py`, `src/jobagents/storage/alertstore.py`, `src/jobagents/storage/snapshot.py`, `infra/`, `.dockerignore`, and their tests (`tests/integration/handlers/`, `tests/unit/alerts/test_formatting.py`, `tests/unit/core/test_metrics.py`, `tests/unit/integrations/test_aws.py`, `tests/unit/ingestion/test_dispatch.py`, `tests/unit/ingestion/test_scanner.py`, `tests/unit/storage/test_alertstore.py`, `tests/unit/storage/test_snapshot.py`)
- Move (`git mv`): `src/jobagents/ingestion/connectors/*` → `src/jobagents/integrations/ats/`, `src/jobagents/ingestion/ats_detect.py` → `src/jobagents/integrations/ats/detect.py`, `src/jobagents/alerts/fastfilter.py` → `src/jobagents/search/prefilter.py` (unchanged until Task 11); tests move to `tests/unit/integrations/ats/` and `tests/unit/search/test_prefilter.py`
- Modify: `src/jobagents/storage/config.py` (read local files with `pathlib`), `src/jobagents/integrations/telegram.py` (drop the SSM factory `telegram_client`), `scripts/build_companies.py` (new import path), `tests/conftest.py` (drop `fake_aws_env`, `state_table`), `tests/unit/storage/test_config.py` (drop the S3 test, pass `Path`s), `pyproject.toml`

**Interfaces:**
- Produces: `jobagents.integrations.ats` with `get_connector(ats: AtsName) -> Connector`, `make_client() -> httpx.AsyncClient`, `Connector`; `jobagents.integrations.ats.detect.detect_ats(url: str) -> tuple[AtsName, str] | None` and `build_rows(...)` (same as before)
- Produces: `load_profile(config_dir: Path) -> Profile`, `load_companies(config_dir: Path) -> list[Company]`, `load_resumes(config_dir: Path, profile: Profile) -> dict[str, str]`

- [ ] **Step 1:** Cherry-pick the Workday fix: `git cherry-pick 8dbef14`. Expected: applies cleanly (it touches only `workday.py` and its test).
- [ ] **Step 2:** Delete and move the files listed above with `git rm -r` / `git mv`; fix imports (`jobagents.ingestion.connectors` → `jobagents.integrations.ats`, `jobagents.ingestion.ats_detect` → `jobagents.integrations.ats.detect`, `jobagents.alerts.fastfilter` → `jobagents.search.prefilter`).
- [ ] **Step 3:** Rewrite `storage/config.py` to read `config_dir / "profile.yaml"` etc. with `Path.read_text(encoding="utf-8-sig")` (Excel BOM). Update `test_config.py`: the three remaining tests call `load_*(EXAMPLES)` / `load_companies(tmp_path)` with `Path`s; delete the moto/S3 test.
- [ ] **Step 4:** `pyproject.toml`: remove `boto3` and `moto`; set the layers contract to

```toml
layers = [
    "jobagents.app",
    "jobagents.bot",
    "jobagents.graphs",
    "jobagents.search",
    "jobagents.llm",
    "jobagents.storage | jobagents.ml",
    "jobagents.integrations",
    "jobagents.domain | jobagents.core",
]
```
  Update the description to "AI job-search agent: finds jobs from a prompt, tailors your resume, applies and asks for referrals, with your approval." Run `uv sync`.
- [ ] **Step 5:** Run `uv run poe check`. Expected: all green; no file left importing `boto3`, `moto`, `jobagents.ingestion` or `jobagents.alerts`.
- [ ] **Step 6:** Commit: `chore: remove the AWS-only v3 code and move connectors under integrations`

### Task 2: Settings, `.env` loading and the CLI skeleton

**Files:**
- Modify: `src/jobagents/core/settings.py`, `tests/unit/core/test_settings.py`, `pyproject.toml` (`[project.scripts] jobagents = "jobagents.app.cli:main"`)
- Create: `src/jobagents/core/envfile.py`, `src/jobagents/app/__init__.py`, `src/jobagents/app/cli.py`, `tests/unit/core/test_envfile.py`, `tests/unit/app/test_cli.py`

**Interfaces:**
- Produces: `Settings` (pydantic-settings, no prefix, `extra="ignore"`) with fields `database_url: str = "postgresql+psycopg://jobagents:jobagents@localhost:5433/jobagents"`, `config_dir: Path = Path("config/local")`, `data_dir: Path = Path("local_cache")`, `model_dir: Path = Path(".models")`, `telegram_bot_token: SecretStr = SecretStr("")`, `telegram_chat_id: str = ""`
- Produces: `load_env_file(path: Path) -> dict[str, str]`, `apply_env_file(path: Path) -> None` (sets only keys not already in `os.environ`)
- Produces: `main(argv: list[str] | None = None) -> int` with subcommands `run`, `find PROMPT`, `db-upgrade`, and `--env-file` (default `.env`). Async work runs via `run_async(coro)`, which uses `asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)` on Windows.

- [ ] **Step 1: Write the failing tests**

```python
def test_env_file_strips_quotes_spaces_and_bom(tmp_path):
    p = tmp_path / ".env"
    p.write_bytes('﻿# c\nTELEGRAM_BOT_TOKEN = " 12:ab "\nEMPTY=\nnot a line\n'.encode())
    assert load_env_file(p) == {"TELEGRAM_BOT_TOKEN": "12:ab", "EMPTY": ""}

def test_env_file_never_overrides_the_real_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "real")
    (tmp_path / ".env").write_text("TELEGRAM_CHAT_ID=file\n")
    apply_env_file(tmp_path / ".env")
    assert os.environ["TELEGRAM_CHAT_ID"] == "real"

def test_missing_env_file_is_fine(tmp_path):
    assert load_env_file(tmp_path / "none") == {}

def test_settings_read_unprefixed_env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x")
    s = Settings()
    assert s.telegram_bot_token.get_secret_value() == "t" and s.database_url.endswith("//x")
    assert "t" not in repr(s)  # the token never shows in logs

def test_cli_help_lists_the_commands(capsys):
    with pytest.raises(SystemExit) as exit_:
        main(["--help"])
    assert exit_.value.code == 0
    out = capsys.readouterr().out
    assert all(cmd in out for cmd in ("run", "find", "db-upgrade"))
```
- [ ] **Step 2:** Run `uv run pytest tests/unit/core tests/unit/app -v`. Expected: FAIL (import errors).
- [ ] **Step 3:** Implement `envfile.py`, the new `Settings`, and `cli.py` with `argparse`. In this task `run`, `find` and `db-upgrade` print "not implemented yet" and return 1; later tasks fill them.
- [ ] **Step 4:** Run the tests. Expected: PASS. Run `uv run jobagents --help`. Expected: usage with the three commands.
- [ ] **Step 5:** Commit: `feat: v4 settings, .env loading and the jobagents CLI`

### Task 3: Postgres in Docker, tables and migrations

**Files:**
- Create: `docker-compose.yml`, `docker/initdb/01-test-db.sql`, `src/jobagents/storage/db.py`, `src/jobagents/storage/tables.py`, `src/jobagents/storage/migrations/` (`env.py`, `script.py.mako`, `versions/0001_initial.py`), `tests/integration/storage/test_db.py`
- Modify: `tests/conftest.py` (DB fixtures, Windows selector loop), `.github/workflows/ci.yml` (Postgres service), `pyproject.toml` (deps), `src/jobagents/app/cli.py` (`db-upgrade`)

**Interfaces:**
- Produces: `make_engine(url: str) -> AsyncEngine`; `make_sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]`; `upgrade_database(url: str) -> None` (sync; runs Alembic to `head` with `script_location` = the package's `storage/migrations`)
- Produces tables (`tables.py`, SQLAlchemy 2.0 typed ORM, `Base(DeclarativeBase)`):
  - `SearchRow` → `searches`: `id` serial pk, `prompt` text, `filters` jsonb, `saved` bool default false, `created_at` timestamptz
  - `JobRow` → `jobs`: `id` serial pk, `source` text, `external_id` text, `origin` text, `title`, `company`, `location_text`, `city` text, `url` text, `apply_url` text null, `url_key` text null **unique**, `ats` text null, `ats_board` text null, `description` text, `skills` jsonb, `experience_min` int null, `posted_at` timestamptz null, `first_seen_at` timestamptz, `dedupe_key` text **unique**, `status` text, `status_reason` text, `embedding` `Vector(384)` null; unique (`source`, `external_id`)
  - `ScoreRow` → `scores`: `job_id` pk fk → jobs, `score` int, `reasons` jsonb, `base_resume` text, `missing_skills` jsonb, `keywords_hit` int, `keywords_total` int, `model` text, `created_at`
  - `LlmCallRow` → `llm_calls`: `id` serial pk, `task` text, `model` text, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` int, `cost_usd` numeric(10,6), `created_at` timestamptz (indexed)
- Produces fixtures in `tests/conftest.py`: `db_url` (session; runs `upgrade_database` once), `sessions` (function; `async_sessionmaker` on a fresh engine, `TRUNCATE ... RESTART IDENTITY CASCADE` on all four tables before each test)

- [ ] **Step 1:** `docker-compose.yml`: service `db`, image `pgvector/pgvector:pg17`, ports `5433:5432`, `POSTGRES_USER/PASSWORD/DB = jobagents`, named volume `pgdata`, healthcheck `pg_isready -U jobagents`, and `./docker/initdb:/docker-entrypoint-initdb.d:ro`. `01-test-db.sql`: `CREATE DATABASE jobagents_test;`. Start Docker Desktop if needed, then `docker compose up -d db`. Expected: `docker compose ps` shows `db` healthy.
- [ ] **Step 2:** `uv add "sqlalchemy[asyncio]>=2.0" "psycopg[binary]>=3.2" alembic pgvector`.
- [ ] **Step 3: Write the failing test**

```python
async def test_migrations_create_the_tables_and_pgvector(sessions):
    async with sessions() as s:
        names = set((await s.execute(text(
            "select tablename from pg_tables where schemaname='public'"))).scalars())
        ext = (await s.execute(text("select extname from pg_extension"))).scalars().all()
    assert {"searches", "jobs", "scores", "llm_calls", "alembic_version"} <= names
    assert "vector" in ext

async def test_job_dedupe_key_is_unique(sessions):
    async with sessions() as s:
        s.add_all([JobRow(**job_row_fields(external_id="1")), JobRow(**job_row_fields(external_id="2"))])
        with pytest.raises(IntegrityError):
            await s.commit()
```
  (`job_row_fields` is a small helper in the test file with every non-null column; both rows share `dedupe_key`.)
- [ ] **Step 4:** Run `uv run pytest tests/integration/storage -v`. Expected: FAIL (no module `jobagents.storage.db`).
- [ ] **Step 5:** Implement `db.py`, `tables.py` and the migration (`0001_initial` runs `CREATE EXTENSION IF NOT EXISTS vector` first). `env.py` uses a plain sync engine from the URL passed through `Config.attributes["url"]` (psycopg 3 serves both modes). In `tests/conftest.py`, on `sys.platform == "win32"` set `asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())` at import time. `cli db-upgrade` calls `upgrade_database(Settings().database_url)` and prints "Database is up to date".
- [ ] **Step 6:** Run the tests. Expected: PASS. Run `uv run jobagents db-upgrade` twice. Expected: both print "Database is up to date".
- [ ] **Step 7:** CI: add a `services.postgres` block (image `pgvector/pgvector:pg17`, `POSTGRES_USER/PASSWORD=jobagents`, `POSTGRES_DB=jobagents_test`, port `5433:5432`, `--health-cmd "pg_isready -U jobagents"`), and `env: TEST_DATABASE_URL: postgresql+psycopg://jobagents:jobagents@localhost:5433/jobagents_test` on the test step.
- [ ] **Step 8:** `uv run poe check`, then commit: `feat: Postgres with pgvector in Docker, tables and Alembic migrations`

### Task 4: Async Telegram client, the bot loop, `/start` and `/status`, `jobagents run`

**Files:**
- Modify: `src/jobagents/integrations/telegram.py`, `tests/unit/integrations/test_telegram.py`, `src/jobagents/app/cli.py`
- Create: `src/jobagents/bot/__init__.py`, `bot/bot.py`, `bot/polling.py`, `bot/formatting.py`, `src/jobagents/storage/jobs.py` (only `count_by_status` in this task), `src/jobagents/app/wiring.py`, `src/jobagents/app/runner.py`, `tests/unit/bot/test_bot.py`, `tests/unit/bot/test_polling.py`, `tests/integration/storage/test_jobs.py`

**Interfaces:**
- Consumes: `Settings`, `make_engine`, `make_sessions`, `upgrade_database`
- Produces: `TelegramClient(token: str, chat_id: str, http: httpx.AsyncClient | None = None)` with `async send(html: str, reply_markup: dict[str, Any] | None = None) -> int` (message id), `async answer_callback(callback_id: str, text: str) -> None`, `async get_updates(offset: int | None, timeout: int) -> list[dict[str, Any]]` (HTTP timeout = `timeout + 10`), `async aclose() -> None`; `TelegramError` never contains the token; `MAX_MESSAGE_CHARS = 4096`
- Produces: `JobStore(sessions)` with `async count_by_status() -> dict[str, int]`
- Produces: `Bot(telegram: TelegramClient, chat_id: str, services: BotServices)` with `async handle(update: dict[str, Any]) -> None`; `BotServices` is a `Protocol` with `async status_text() -> str` (Task 13 adds `find`, `save`, `searches`, `unsave`)
- Produces: `async poll_updates(telegram: TelegramClient, bot: Bot, stop: asyncio.Event, timeout: int = 50) -> None`
- Produces: `AppContext` dataclass (`settings`, `engine`, `sessions`, `telegram`, `jobs: JobStore`) and `async build_app(settings: Settings) -> AppContext`, `async close_app(ctx) -> None`; `async run_forever(ctx: AppContext, stop: asyncio.Event) -> None`

- [ ] **Step 1: Write the failing tests**

```python
async def test_get_updates_returns_the_result_list(respx_mock):
    respx_mock.post(f"{BASE}/getUpdates").respond(json={"ok": True, "result": [{"update_id": 7}]})
    assert await client.get_updates(offset=None, timeout=1) == [{"update_id": 7}]

async def test_errors_never_contain_the_token(respx_mock):
    respx_mock.post(f"{BASE}/sendMessage").respond(401, json={"description": "Unauthorized"})
    with pytest.raises(TelegramError) as err:
        await client.send("hi")
    assert TOKEN not in str(err.value) and "401" in str(err.value)

async def test_bot_ignores_other_chats(fake_telegram):
    await bot.handle(update(chat_id=999, text="/status"))
    assert fake_telegram.sent == []

async def test_status_reply(fake_telegram):
    await bot.handle(update(chat_id=CHAT, text="/status"))
    assert "Running" in fake_telegram.sent[0]

async def test_polling_survives_a_handler_error_and_advances_the_offset(...):
    # first update makes bot.handle raise; the loop logs it, keeps going, and asks
    # for offset 8 next (update_id 7 + 1), then stops when `stop` is set
```
  `fake_telegram` is a conftest fixture: an object with `sent: list[str]` and async `send`/`answer_callback`/`get_updates`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Rewrite `TelegramClient` on `httpx.AsyncClient` (keep the token-free errors and the quiet httpx logger; add `get_updates` from PR #8's `c5fd149`). Implement `Bot.handle` (`/start` → help text listing the commands; `/status` → `services.status_text()`; anything from another chat → ignored), `poll_updates`, `JobStore.count_by_status`, `build_app`, `run_forever` (runs `poll_updates` until `stop`), and `cli run`: apply `.env`, refuse to start without `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (exit 2 with a one-line message), run `upgrade_database`, then `run_async(...)`; Ctrl+C sets `stop` and closes cleanly. In this task `status_text()` returns `"✅ Running · database ok · jobs stored: N"`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Manual check.** `docker compose up -d db`, then `uv run jobagents run`; send `/status` to the bot. Expected: the reply arrives on the phone. Ctrl+C. Expected: exits without a traceback.
- [ ] **Step 6:** `uv run poe check`; commit: `feat: async Telegram bot with /start and /status, run by jobagents run`

### Task 5: Docs for v4

**Files:**
- Delete: `docs/architecture/design.md` (v3), `docs/ROADMAP.md` (old), `docs/plans/phase-1-instant-alerts.md`, `docs/guides/aws-account.md`
- Move: `docs/architecture/design-v4.md` → `docs/architecture/design.md` (set "Status: approved 2026-12-08")
- Create: `docs/ROADMAP.md` (M0–M7 table from design §14, linking this plan), ADRs `0005-open-job-search-via-freehire.md`, `0006-approve-each-and-user-sent-linkedin.md`, `0007-local-first-single-process-with-postgres.md`, `0008-langgraph-with-the-anthropic-sdk.md` (template format, ~15 lines each, content from design §4, §6, §11)
- Modify: ADRs 0001–0003 status → "Superseded by 0005/0007" ; `docs/architecture/adr/README.md` index; `README.md` (v4 pitch, status table M0–M7, stack, quick start: `docker compose up -d db`, `uv sync`, `uv run jobagents run`); `docs/architecture/project-structure.md` (new tree, packages and layers above); `docs/guides/local-setup.md` (Docker, `.env`, `jobagents db-upgrade`, `jobagents run`); `docs/guides/telegram-bot.md` (values go in `.env`; drop the AWS section); `docs/guides/github-repo.md` (drop the AWS variables); `scripts/README.md`; `.env.example` (`TELEGRAM_BOT_TOKEN=`, `TELEGRAM_CHAT_ID=`, `DATABASE_URL=`, `ANTHROPIC_API_KEY=` with a comment pointing at `ant auth login`); `CONTRIBUTING.md` and `SECURITY.md` (secrets in `.env` / `local_cache/`, no AWS)

- [ ] **Step 1:** Make the changes. Every link in the changed docs resolves: `grep -rn "aws-account\|phase-1-instant\|design-v4" docs README.md` returns nothing.
- [ ] **Step 2:** `uv run poe check`. Expected: green.
- [ ] **Step 3:** Commit: `docs: v4 design, roadmap, ADRs and setup guides`

**M0 ends here: open the PR for `feat/v4-m0`, and close PR #8 with a comment pointing to it (its two useful pieces are in Task 1 and Task 4).**

---

# M1 — Find and score

Branch `feat/v4-m1` from `feat/v4-m0`.

### Task 6: Domain models for search

**Files:**
- Modify: `src/jobagents/domain/models.py`, `src/jobagents/domain/profile.py`, `config/examples/profile.yaml`, `tests/unit/domain/test_models.py`, `tests/unit/domain/test_profile.py`, `tests/conftest.py` (`make_job` → builds `JobCandidate`; add `make_stored_job`)
- Create: `src/jobagents/domain/search.py`, `domain/scoring.py`, `domain/llm.py`, `domain/urls.py` and tests `tests/unit/domain/test_search.py`, `test_scoring.py`, `test_urls.py`

**Interfaces:**
- Produces in `models.py` (removes `Job` and `AlertDecision`): `JobStatus = Literal["found", "dropped", "kept", "duplicate", "scored", "shortlisted"]`;
  `JobCandidate(BaseModel)`: `source: str`, `external_id: str`, `origin: str = ""`, `title: str`, `company: str`, `location_text: str`, `city: str`, `url: str`, `posted_at: datetime | None`, `description: str = ""` (truncated to `MAX_DESCRIPTION_CHARS`), `skills: list[str] = []`, `experience_min: int | None = None`, property `dedupe_key -> str` = `f"{norm(company)}|{norm(title)}|{city}"` where `norm` lowercases and collapses every run of non-alphanumerics to one space;
  `StoredJob(JobCandidate)`: `id: int`, `first_seen_at: datetime`, `status: JobStatus`, `apply_url: str | None = None`, `ats: str | None = None`, `ats_board: str | None = None`
- Produces `SearchFilters(BaseModel)`: `query: str = ""` (short role phrase for full-text search), `skills: list[str] = []`, `cities: list[str] = []` (target-city names as in the profile), `experience_min: int | None = None`, `experience_max: int | None = None`, `posted_within_days: int = 7`, `company_types: list[str] = []`; `is_empty() -> bool` (no query and no skills); `describe() -> str` e.g. `"backend engineer · nodejs, java · Pune, Bangalore · 2–6 yrs · last 7 days"`. `SavedSearch(BaseModel)`: `id: int`, `prompt: str`, `filters: SearchFilters`, `created_at: datetime`
- Produces `JobScore(BaseModel)`: `score: int` (0–100), `reasons: list[str]`, `base_resume: str`, `missing_skills: list[str] = []`, `keywords_hit: int`, `keywords_total: int`; `keyword_coverage(keywords: list[str], resume_texts: list[str]) -> tuple[int, int]` (case-insensitive whole-word match; duplicates counted once)
- Produces `LlmUsage(BaseModel)`: `model`, `input_tokens`, `output_tokens`, `cache_read_tokens = 0`, `cache_write_tokens = 0`; `LlmCall(BaseModel)`: `task: str`, `usage: LlmUsage`, `cost_usd: float`, `at: datetime`
- Produces `canonical_url(url: str) -> str`: lowercased host, no `www.`, no trailing slash, query without `utm_*`, `src`, `ref`, `source`, `gh_src`, remaining keys sorted; scheme dropped
- Produces `Profile` v4: removes `title_include`, `instant_min_similarity`, `digest_min_similarity`, `quiet_start`, `quiet_end`; adds `prefilter_min_similarity: float = 0.60`, `min_fit_score: int = 70`, `max_age_days: int = 7`, `max_scored_per_search: int = 40`, `saved_search_times: list[time] = [time(9, 0), time(18, 0)]`, `llm_monthly_budget_usd: float = 20.0`; unknown keys in an old `profile.yaml` are ignored

- [ ] **Step 1: Write the failing tests**

```python
def test_dedupe_key_ignores_case_and_punctuation(make_job):
    a = make_job(company="Acme, Inc.", title="Backend Engineer - Node.js", city="pune")
    b = make_job(company="ACME Inc", title="backend engineer  node js", city="pune")
    assert a.dedupe_key == b.dedupe_key

def test_canonical_url_drops_tracking_and_keeps_ids():
    assert canonical_url("https://www.Stripe.com/jobs/listing/x/?gh_jid=123&utm_source=freehire.me") \
        == "stripe.com/jobs/listing/x?gh_jid=123"

def test_keyword_coverage_is_whole_word_and_case_insensitive():
    assert keyword_coverage(["Java", "Go", "AWS", "java"], ["Java 17, AWS Lambda; Google"]) == (2, 3)

def test_filters_describe_and_empty():
    f = SearchFilters(query="backend engineer", skills=["nodejs"], cities=["pune"],
                      experience_min=2, experience_max=6)
    assert f.describe() == "backend engineer · nodejs · Pune · 2–6 yrs · last 7 days"
    assert SearchFilters(cities=["pune"]).is_empty()

def test_old_profile_keys_are_ignored():
    p = Profile.model_validate({**MINIMAL, "title_include": ["x"], "quiet_start": "23:00"})
    assert p.min_fit_score == 70 and p.saved_search_times == [time(9, 0), time(18, 0)]
```
- [ ] **Step 2:** Run `uv run pytest tests/unit/domain -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. Update `config/examples/profile.yaml` to the v4 fields; `search/prefilter.py` keeps compiling by importing `JobCandidate` (its v3 logic is replaced in Task 11; adjust its old tests minimally or mark them for Task 11 by deleting the instant/digest/quiet ones now).
- [ ] **Step 4:** Run the tests and `uv run poe check`. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: v4 domain models for jobs, searches, scores and LLM calls`

### Task 7: freehire client

**Files:**
- Create: `src/jobagents/integrations/freehire.py`, `tests/unit/integrations/test_freehire.py`, `tests/fixtures/freehire_search.json` (a real response trimmed to 3 jobs, recorded with `curl -A "job-agents/0.1" "https://freehire.me/api/v1/jobs/search?cities=Pune&skills=nodejs&limit=3"`)

**Interfaces:**
- Produces: `BASE_URL = "https://freehire.me/api/v1"`, `USER_AGENT = "job-agents/0.1"`, `PAGE_SIZE = 50`; `FreehireError(Exception)`; `FreehireIgnored(FreehireError)` with `params: list[str]` and `values: dict[str, list[str]]`;
  `FreehireClient(http: httpx.AsyncClient)` with `async search_jobs(params: list[tuple[str, str]], limit: int, offset: int) -> tuple[list[dict[str, Any]], int]` (jobs, `meta.total`; calls `GET /jobs/search`), `async resolve_city(name: str, country: str = "in") -> str | None` (`GET /geo/cities?q=&country=`, first `data[].value`, cached per client), `async resolve_redirect(url: str) -> str` (GET without following; a 3xx returns its `Location`, anything else returns `url`)

- [ ] **Step 1: Write the failing tests**

```python
async def test_search_returns_jobs_and_total(respx_mock, load_fixture): ...
    # asserts len(jobs) == 3, total == fixture meta.total, request had User-Agent "job-agents/0.1"

async def test_ignored_params_raise_instead_of_returning_the_catalogue(respx_mock):
    respx_mock.get(f"{BASE_URL}/jobs/search").respond(json={"data": [{"title": "x"}],
        "meta": {"total": 9197669, "ignored_params": [{"param": "citys"}]}})
    with pytest.raises(FreehireIgnored) as err:
        await client.search_jobs([("citys", "Pune")], limit=10, offset=0)
    assert err.value.params == ["citys"]

async def test_ignored_values_are_reported(respx_mock):  # meta.ignored_values {"skills": ["nodejss"]}
    ...  # FreehireIgnored with values == {"skills": ["nodejss"]}

async def test_resolve_city_returns_the_canonical_name(respx_mock):
    respx_mock.get(f"{BASE_URL}/geo/cities").respond(json={"data": [{"value": "Bengaluru", "country": "in"}]})
    assert await client.resolve_city("bangalore") == "Bengaluru"

async def test_resolve_redirect_reads_location(respx_mock):
    respx_mock.get("https://freehire.me/api/v1/go/x").respond(302, headers={"Location": "https://boards.greenhouse.io/acme/jobs/1"})
    assert await client.resolve_redirect("https://freehire.me/api/v1/go/x") == "https://boards.greenhouse.io/acme/jobs/1"

async def test_http_errors_become_freehire_errors(respx_mock):  # 429 -> FreehireError("search failed: 429")
```
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. Check `meta.ignored_params` and `meta.ignored_values` on every list response before returning.
- [ ] **Step 4:** Run. Expected: PASS. Commit: `feat: freehire API client that refuses silently ignored filters`

### Task 8: Job sources (freehire and watched companies)

**Files:**
- Create: `src/jobagents/search/__init__.py`, `search/sources.py`, `tests/unit/search/test_sources.py`

**Interfaces:**
- Consumes: `FreehireClient`, `FreehireIgnored`, `get_connector`, `match_city`, `html_to_text`, `SearchFilters`, `JobCandidate`, `Profile`, `Company`
- Produces: `freehire_params(filters: SearchFilters, cities: list[str]) -> list[tuple[str, str]]` — `q` = `filters.query` (if any), one `skills` per skill, one `cities` per resolved city (cities only, never `countries`: they OR together), `experience_years_min/max` when set plus `experience_include_unspecified=true`, `posted_within_days`, one `company_type` per company type, `sort`/`order` for newest first (exact values from `https://freehire.me/openapi.yaml`);
  `async freehire_jobs(client: FreehireClient, filters: SearchFilters, profile: Profile, max_results: int = 150) -> list[JobCandidate]` — resolves each target city once, pages by `PAGE_SIZE` until `max_results` or `total`; on `FreehireIgnored` drops the named values (or params) and retries once, then gives up with that error; maps a freehire job to `JobCandidate(source="freehire", external_id=public_slug, origin=source, title, company, location_text=location, city=match_city(location, profile.target_cities, profile.include_remote_india) or "", url=apply_url, posted_at, description=html_to_text(description), skills, experience_min=enrichment.experience_years_min)`;
  `async watched_jobs(companies: list[Company], profile: Profile, http: httpx.AsyncClient, now: datetime) -> tuple[list[JobCandidate], dict[str, str]]` — fetches every board (10 at a time; one failing board is reported in the errors dict, never stops the others), keeps target-city jobs (the rule from the old scanner's `_keep_target_jobs`), and sets `source=company.ats`, `company=company.name`

- [ ] **Step 1: Write the failing tests**

```python
def test_params_use_cities_not_countries_and_keep_unspecified_experience():
    p = freehire_params(SearchFilters(query="backend", skills=["nodejs", "java"],
                        experience_min=2, experience_max=6), ["Pune", "Bengaluru"])
    assert ("cities", "Pune") in p and ("cities", "Bengaluru") in p
    assert not any(k == "countries" for k, _ in p)
    assert ("experience_include_unspecified", "true") in p and p.count(("skills", "java")) == 1

async def test_unknown_skill_is_dropped_and_the_search_retried(...):
    # first call raises FreehireIgnored(values={"skills": ["nodejss"]}); second call is
    # made without ("skills","nodejss") and its jobs are returned

async def test_freehire_job_maps_to_a_candidate(...):  # from the recorded fixture: city "pune",
    # url startswith "https://freehire.me/api/v1/go/", skills non-empty, description has no "<"

async def test_one_failing_board_does_not_stop_the_others(...):
    # two companies, one board answers 500: jobs from the other are returned,
    # errors == {"broken-co": "HTTPStatusError: ..."}
```
- [ ] **Step 2:** Run. Expected: FAIL. **Step 3:** Implement. **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: job sources for freehire search and watched company boards`

### Task 9: Stores for jobs, searches and LLM calls

**Files:**
- Modify: `src/jobagents/storage/jobs.py`, `tests/integration/storage/test_jobs.py`
- Create: `storage/searches.py`, `storage/llm_calls.py`, `tests/integration/storage/test_searches.py`, `test_llm_calls.py`

**Interfaces:**
- Produces `JobStore` methods: `async add_new(jobs: list[JobCandidate], now: datetime) -> list[StoredJob]` (inserts in input order, status `"found"`; skips a job whose (`source`, `external_id`) or `dedupe_key` is already stored or appeared earlier in the same batch; returns only the inserted ones); `async mark(job_id: int, status: JobStatus, reason: str = "") -> None`; `async set_link(job_id: int, apply_url: str, ats: str | None, ats_board: str | None) -> bool` (stores `url_key = canonical_url(apply_url)`; returns False and marks the job `"duplicate"` when another job already has that `url_key`); `async set_embedding(job_id: int, vector: list[float]) -> None`; `async save_score(job_id: int, score: JobScore, model: str) -> None`; `async count_by_status() -> dict[str, int]`
- Produces `SearchStore(sessions)`: `async add(prompt: str, filters: SearchFilters, now: datetime) -> int`; `async save_latest() -> SavedSearch | None`; `async list_saved() -> list[SavedSearch]`; `async unsave(search_id: int) -> bool`; `async get(search_id: int) -> SavedSearch | None`
- Produces `LlmCallStore(sessions)`: `async record(call: LlmCall) -> None`; `async spent_since(start: datetime) -> float`

- [ ] **Step 1: Write the failing tests** (all against real Postgres through the `sessions` fixture)

```python
async def test_add_new_skips_known_and_repeated_jobs(sessions, make_job):
    store = JobStore(sessions)
    first = await store.add_new([make_job(external_id="1"), make_job(external_id="1")], NOW)
    again = await store.add_new([make_job(external_id="1"), make_job(external_id="2", title="Other")], NOW)
    assert [j.external_id for j in first] == ["1"] and [j.external_id for j in again] == ["2"]

async def test_same_title_company_city_from_another_source_is_skipped(sessions, make_job): ...
    # source "freehire" then source "greenhouse", same company/title/city -> second skipped

async def test_set_link_detects_a_duplicate_url(sessions, make_job):
    a, b = await store.add_new([make_job(external_id="1"), make_job(external_id="2", title="B")], NOW)
    assert await store.set_link(a.id, "https://boards.greenhouse.io/acme/jobs/9?utm_source=x", "greenhouse", "acme")
    assert not await store.set_link(b.id, "https://boards.greenhouse.io/acme/jobs/9", "greenhouse", "acme")
    assert (await store.count_by_status())["duplicate"] == 1

async def test_save_latest_and_unsave(sessions): ...
async def test_spent_since_sums_only_calls_after_start(sessions): ...  # 0.5 before, 0.25 + 0.125 after -> 0.375
```
- [ ] **Step 2:** Run. Expected: FAIL. **Step 3:** Implement (use `INSERT ... ON CONFLICT DO NOTHING RETURNING` or check-then-insert in one transaction; both unique constraints must hold). **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: Postgres stores for jobs, searches and the LLM cost log`

### Task 10: The LLM client with cost logging and the monthly cap

**Files:**
- Create: `src/jobagents/llm/__init__.py`, `llm/models.py`, `llm/client.py`, `tests/unit/llm/test_client.py`; add a `FakeLlm` fixture to `tests/conftest.py`
- Modify: `pyproject.toml` (`uv add anthropic`)

**Interfaces:**
- Consumes: `LlmCallStore`, `LlmCall`, `LlmUsage`
- Produces `llm/models.py`: `HAIKU = "claude-haiku-5-5"`, `SONNET = "claude-sonnet-5-5"`; `PRICES: dict[str, Price]` with `Price(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125)` for Haiku and `Price(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50)` for Sonnet (USD per million tokens; Haiku's cache prices are estimates at 0.1× and 1.25× input — the tokens involved are tiny); `cost_usd(usage: LlmUsage) -> float`
- Produces `llm/client.py`: `Effort = Literal["low", "medium", "high"]`; `BudgetExceeded(Exception)`; `LlmRefused(Exception)`;
  `class Llm(Protocol): async def parse(self, *, task: str, model: str, system: str, user: str, output: type[T], effort: Effort = "low", max_tokens: int = 4000) -> T`;
  `AnthropicLlm(client: AsyncAnthropic, calls: LlmCallStore, monthly_budget_usd: float, timezone: str, clock: Callable[[], datetime])` — before each call: if `calls.spent_since(start of this month in timezone) >= monthly_budget_usd` raise `BudgetExceeded`; calls `client.messages.parse(model=, max_tokens=, system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}], messages=[{"role": "user", "content": user}], output_format=output, output_config={"effort": effort})`; records an `LlmCall` from `response.usage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`; missing → 0) even when the model refuses; `stop_reason == "refusal"` raises `LlmRefused`; returns `response.parsed_output`
- Produces the `fake_llm` fixture: `FakeLlm` with `responses: dict[str, list[BaseModel | Exception]]` keyed by task, popping one per call; records `calls: list[dict]` (task, model, system, user)

- [ ] **Step 1:** Read the Anthropic Python SDK's `messages.parse` signature in the installed package (`.venv/Lib/site-packages/anthropic/resources/messages/messages.py`) and confirm that `output_config={"effort": ...}` can be passed alongside `output_format`; if the SDK merges them differently, follow the SDK and record a ledger ruling.
- [ ] **Step 2: Write the failing tests** (the SDK client is replaced by a stub object whose `messages.parse` is an `AsyncMock` returning a `SimpleNamespace(parsed_output=..., stop_reason="end_turn", usage=SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0, cache_creation_input_tokens=0))`)

```python
def test_haiku_cost():
    assert cost_usd(LlmUsage(model=HAIKU, input_tokens=1_000_000, output_tokens=1_000_000)) == pytest.approx(0.60)

async def test_parse_records_cost_and_caches_the_system_prompt(sessions): ...
    # one llm_calls row with cost 0.0002; parse called with system[0]["cache_control"] == {"type": "ephemeral"}

async def test_budget_reached_raises_before_calling_the_api(sessions): ...
    # llm_calls already holds $20 this month (IST) -> BudgetExceeded, stub not awaited

async def test_last_months_spend_does_not_count(sessions): ...
    # $25 recorded on 2026-11-30 23:00 IST, clock 2026-12-01 00:30 IST -> call allowed

async def test_refusal_is_recorded_and_raised(sessions): ...
```
- [ ] **Step 3:** Run. Expected: FAIL. **Step 4:** Implement. **Step 5:** Run. Expected: PASS.
- [ ] **Step 6:** Commit: `feat: Claude client with structured output, cost log and monthly cap`

### Task 11: Prompt parser, prefilter and scorer

**Files:**
- Create: `src/jobagents/search/prompt.py`, `search/scoring.py`, `tests/unit/search/test_prompt.py`, `tests/unit/search/test_scoring.py`
- Modify: `src/jobagents/search/prefilter.py`, `tests/unit/search/test_prefilter.py`

**Interfaces:**
- Consumes: `Llm`, `HAIKU`, `SearchFilters`, `JobCandidate`, `StoredJob`, `JobScore`, `keyword_coverage`, `Profile`, `Embedder`, `parse_min_years`
- Produces `prompt.py`: `PromptNotUnderstood(Exception)`; `async parse_prompt(prompt: str, llm: Llm, profile: Profile) -> SearchFilters` — task `"prompt_filters"`, model `HAIKU`, effort `low`, output `SearchFilters`. The system prompt states the defaults: cities = the profile's target cities when the prompt names none; experience `my_years - 1` to `my_years + max_years_gap` when unstated; `posted_within_days = profile.max_age_days`; `query` is a short role phrase; skills are lowercase technology names. After the call: cities are normalised with `normalise_city_names` and only target cities are kept (none left → the profile's); `is_empty()` → raise `PromptNotUnderstood`
- Produces `prefilter.py`: `PrefilterResult(BaseModel)`: `keep: bool`, `reason: str`, `similarity: float`, `best_resume: str | None`; `Prefilter(profile: Profile, resumes: dict[str, str], embedder: Embedder)` with `check(job: JobCandidate, now: datetime) -> PrefilterResult` and `embed(job: JobCandidate) -> list[float]`. Rules, first match wins: no city → `"location"`; a `title_exclude` word (whole word, existing `_words_pattern`) → `"excluded title"`; `job.experience_min` (else `parse_min_years(description)`) > `my_years + max_years_gap` → `"experience"`; `posted_at` older than `max_age_days` → `"too old"`; similarity to the closest resume < `prefilter_min_similarity` → `"low similarity"`; otherwise keep, reason `"ok"`
- Produces `scoring.py`: `ScoreOutput(BaseModel)`: `score: int`, `reasons: list[str]` (at most 3, each under 100 chars), `base_resume: str`, `missing_skills: list[str]`, `job_keywords: list[str]` (at most 25); `Scorer(llm: Llm, resumes: dict[str, str])` with `async score(job: StoredJob) -> JobScore` — task `"score"`, model `HAIKU`, effort `low`; the system prompt (cached) holds the instructions and every resume under its name; the user message holds title, company, location, required experience, skills and the description. Keyword coverage uses `job.skills` when non-empty, else `job_keywords`, against all resume texts. An unknown `base_resume` falls back to the first resume name. `score` is clamped to 0–100

- [ ] **Step 1: Write the failing tests**

```python
async def test_prompt_without_a_role_is_not_understood(fake_llm, profile):
    fake_llm.responses["prompt_filters"] = [SearchFilters()]
    with pytest.raises(PromptNotUnderstood):
        await parse_prompt("hi", fake_llm, profile)

async def test_unknown_cities_fall_back_to_the_profile(fake_llm, profile):
    fake_llm.responses["prompt_filters"] = [SearchFilters(query="backend", cities=["Chennai"])]
    assert (await parse_prompt("backend roles in chennai", fake_llm, profile)).cities == profile.target_cities

def test_prefilter_drops_old_jobs(...):  # posted 8 days ago, max_age_days 7 -> keep False, "too old"
def test_prefilter_uses_freehire_experience_over_text(...):  # experience_min 8, text says 2 -> "experience"
def test_prefilter_keeps_a_close_match(...):  # fake embedder returns identical vectors -> keep, "ok"

async def test_score_uses_job_skills_for_coverage_and_never_sends_contact_details(fake_llm, make_stored_job):
    fake_llm.responses["score"] = [ScoreOutput(score=84, reasons=["Node + AWS"], base_resume="nodejs",
                                               missing_skills=[], job_keywords=["ignored"])]
    s = await Scorer(fake_llm, {"nodejs": "Node.js AWS Kafka"}).score(make_stored_job(skills=["nodejs", "aws", "go"]))
    assert (s.score, s.keywords_hit, s.keywords_total) == (84, 1, 3)

async def test_unknown_base_resume_falls_back(...):  # base_resume "python" -> first resume name
```
  (`nodejs` vs "Node.js": coverage matches whole words, so the resume text must contain the token; the test above therefore expects 1 hit, "aws".)
- [ ] **Step 2:** Run. Expected: FAIL. **Step 3:** Implement (rewrite the prefilter from the v3 fast filter; delete the instant/digest/quiet code and tests). **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: prompt-to-filters, prefilter and fit scoring`

### Task 12: The search graph

**Files:**
- Create: `src/jobagents/graphs/__init__.py`, `graphs/search.py`, `tests/integration/graphs/test_search.py`
- Modify: `pyproject.toml` (`uv add langgraph`)

**Interfaces:**
- Consumes: everything from Tasks 6–11, `detect_ats`, `canonical_url`
- Produces: `ScoredJob(BaseModel)`: `job: StoredJob`, `score: JobScore`; `SearchOutcome(BaseModel)`: `search_id: int`, `filters: SearchFilters`, `found: int`, `new: int`, `kept: int`, `scored: int`, `unscored: int`, `shortlisted: list[ScoredJob]` (score ≥ `min_fit_score`, best first), `budget_hit: bool`, `errors: list[str]`;
  `SearchDeps` dataclass: `llm: Llm`, `freehire: FreehireClient`, `http: httpx.AsyncClient`, `jobs: JobStore`, `searches: SearchStore`, `prefilter: Prefilter`, `scorer: Scorer`, `profile: Profile`, `companies: list[Company]`, `clock: Callable[[], datetime]`;
  `build_search_graph(deps: SearchDeps)` → a compiled LangGraph `StateGraph` with nodes `parse → fetch → store → prefilter → resolve → score`; `async run_search(deps: SearchDeps, *, prompt: str | None = None, saved: SavedSearch | None = None) -> SearchOutcome` (exactly one of the two; a prompt is parsed and stored with `SearchStore.add`, a saved search reuses its filters and id). `PromptNotUnderstood` propagates from `run_search`
- Node behaviour: **fetch** runs `freehire_jobs` and `watched_jobs` together; a failing source adds a line to `errors` and the other still counts. **store** calls `add_new`. **prefilter** marks `"dropped"` with the reason or `"kept"` and stores the embedding. **resolve** (5 at a time): freehire URLs (host `freehire.me`) go through `resolve_redirect`; then `detect_ats` on the final URL; `set_link`; duplicates leave the run. **score**: the kept jobs sorted by similarity, at most `max_scored_per_search`, 5 at a time; `save_score` then mark `"shortlisted"` (≥ `min_fit_score`) or `"scored"`; `BudgetExceeded` stops all remaining scoring and sets `budget_hit`; `LlmRefused` skips that job; jobs never scored count in `unscored`

- [ ] **Step 1: Write the failing tests** (real Postgres; `FakeLlm`; respx for freehire and one Greenhouse board; a fake embedder that returns the same vector for everything)

```python
async def test_prompt_to_shortlist_end_to_end(...):
    # freehire returns 2 jobs (one in Pune, one in Chennai); fake scores 84
    out = await run_search(deps, prompt="node backend pune")
    assert (out.found, out.new, out.kept, out.scored) == (2, 2, 1, 1)
    assert out.shortlisted[0].score.score == 84

async def test_same_job_from_freehire_and_a_watched_board_is_shown_once(...):
    # freehire job's apply_url redirects to https://boards.greenhouse.io/acme/jobs/9;
    # the watched Greenhouse board lists the same job with a different title spelling
    out = await run_search(deps, prompt="...")
    assert len(out.shortlisted) == 1 and (await deps.jobs.count_by_status())["duplicate"] == 1

async def test_budget_hit_keeps_what_was_scored(...):
    # 3 kept jobs; fake_llm.responses["score"] = [ScoreOutput(...90...), BudgetExceeded()]
    # (scoring concurrency 1 in this test) -> scored 1, unscored 2, budget_hit True, shortlist has 1

async def test_second_run_finds_nothing_new(...):
    await run_search(deps, prompt="p"); out = await run_search(deps, prompt="p")
    assert out.new == 0 and out.shortlisted == []

async def test_freehire_down_still_returns_watched_jobs(...):  # freehire 503 -> errors has one line, watched job scored
```
  (Scoring concurrency comes from a module constant `SCORE_CONCURRENCY = 5`; the budget test patches it to 1.)
- [ ] **Step 2:** Run. Expected: FAIL. **Step 3:** Implement. **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit: `feat: LangGraph search pipeline from prompt to shortlist`

### Task 13: `/find`, saved searches on Telegram, and `jobagents find`

**Files:**
- Modify: `src/jobagents/bot/bot.py`, `bot/formatting.py`, `src/jobagents/app/wiring.py`, `app/cli.py`, `tests/unit/bot/test_bot.py`
- Create: `tests/unit/bot/test_formatting.py`

**Interfaces:**
- Consumes: `run_search`, `SearchOutcome`, `PromptNotUnderstood`, `SearchStore`, `LlmCallStore`, `AnthropicLlm`, `FastEmbedder`, `load_profile`, `load_companies`, `load_resumes`
- Produces `BotServices` additions: `async find(prompt: str) -> SearchOutcome`, `async save_latest() -> SavedSearch | None`, `async list_saved() -> list[SavedSearch]`, `async unsave(search_id: int) -> bool`; and `AppServices` in `app/wiring.py`, the real implementation (holds `SearchDeps`, the stores and the profile; `find` calls `run_search(deps, prompt=...)`, and it adds `async run_saved(saved: SavedSearch) -> SearchOutcome`)
- Produces `formatting.py`: `format_results(outcome: SearchOutcome, limit: int = 10) -> str`, `format_saved(searches: list[SavedSearch]) -> str`, `format_status(counts: dict[str, int], spent_usd: float, budget_usd: float, saved: int) -> str`, `city_label(city: str) -> str` (from the v3 formatter: `remote-india` → "Remote (India)", `multiple` → "Multiple locations", else title case)
- Results message layout:

```
🔎 backend engineer · nodejs, java · Pune, Bangalore · 2–6 yrs · last 7 days
Found 84 · new 31 · good fit 7

1. Backend Engineer — Razorpay, Bangalore · fit 84 · 18/22
   Node + AWS Lambda, payments microservices
…
⚠️ Monthly AI budget reached: 12 jobs weren't scored.     (only when budget_hit)
⚠️ freehire: search failed: 503                          (one line per error)
```
  Titles link to `apply_url or url`; every user-visible string is `html.escape`d; at most `limit` jobs; the whole text is cut to fit `MAX_SAFE_CHARS = 4000` by dropping jobs from the end and adding "…and N more". No shortlist → "No new jobs above fit 70 this time."
- Bot behaviour: `/find <text>` and any plain text that isn't a command start a search in a background task and reply at once with "🔎 Searching…"; while one runs, another request gets "Still working on your last search."; `PromptNotUnderstood` → "Tell me what jobs you want, for example: backend Node.js roles in Pune, 3–5 years."; `BudgetExceeded` from parsing → "Monthly AI budget reached ($20). Raise it in profile.yaml or wait for next month."; any other error → "Search failed: <ErrorType>" (logged with traceback). `/save` → "Saved: <describe()>. It runs at 09:00 and 18:00." (or "Nothing to save yet."); `/searches` → numbered list with ids; `/unsave <id>`; `/status` → counts, spend this month and the budget, saved searches
- CLI: `jobagents find "<prompt>"` runs one search and prints the results message with tags stripped; `--send` also sends it to Telegram

- [ ] **Step 1: Write the failing tests**

```python
def test_results_are_escaped_and_short(scored_job_factory):
    jobs = [scored_job_factory(title=f"C++ & <Go> engineer {i}" + "x" * 300) for i in range(30)]
    text = format_results(outcome_with(jobs))
    assert "&lt;Go&gt;" in text and "<Go>" not in text and len(text) <= 4000 and "more" in text

def test_budget_note_and_errors_are_shown(): ...
async def test_greeting_is_not_a_search(fake_telegram, services):  # services.find raises PromptNotUnderstood
    await bot.handle(update(text="hi")); await bot.wait_idle()
    assert "Tell me what jobs you want" in fake_telegram.sent[-1]
async def test_second_find_while_busy_is_refused(...): ...
async def test_save_reply_mentions_the_times(...): ...
```
  (`Bot.wait_idle()` awaits the running search task; tests use it instead of sleeping.)
- [ ] **Step 2:** Run. Expected: FAIL. **Step 3:** Implement; `wiring.py` builds `AnthropicLlm(AsyncAnthropic(), ...)`, `FastEmbedder(settings.model_dir)`, the stores, `FreehireClient(make_client())` (its `User-Agent` is `job-agents/0.1`), `Prefilter` and `Scorer` from `config_dir`. **Step 4:** Run. Expected: PASS.
- [ ] **Step 5: Manual check.** With `ANTHROPIC_API_KEY` in `.env` (or `ant auth login`): `uv run jobagents find "backend Node.js or Java roles in Pune or Bangalore, 3-5 years"`. Expected: a results list with real jobs and fit scores; `select sum(cost_usd) from llm_calls` is under $0.10.
- [ ] **Step 6:** Commit: `feat: /find, /save and /searches on Telegram, and jobagents find`

### Task 14: Saved searches on a schedule, and the M1 docs

**Files:**
- Create: `src/jobagents/app/scheduler.py`, `tests/unit/app/test_scheduler.py`
- Modify: `src/jobagents/app/runner.py`, `pyproject.toml` (`uv add "apscheduler>=3.11,<4"`), `README.md` (status: M0 and M1 done; how to use `/find`), `docs/guides/local-setup.md` (Anthropic key, `/find`, `/save`), `docs/ROADMAP.md` (M0, M1 ✅), `.env.example`

**Interfaces:**
- Consumes: `SearchStore.list_saved`, `run_search`, `format_results`, `TelegramClient.send`, `Profile.saved_search_times`, `Profile.timezone`
- Produces: `async run_saved_searches(services: AppServices, telegram: TelegramClient) -> int` (runs every saved search one after another, sends each result that has a shortlist or an error, returns how many ran; one failing search sends "Saved search #N failed: <ErrorType>" and the rest still run); `build_scheduler(profile: Profile, job: Callable[[], Awaitable[int]]) -> AsyncIOScheduler` (one `CronTrigger(hour=, minute=, timezone=profile.timezone)` per `saved_search_times` entry, `max_instances=1`, `coalesce=True`)

- [ ] **Step 1: Write the failing tests**

```python
def test_scheduler_has_one_ist_trigger_per_time(profile):
    s = build_scheduler(profile, job=AsyncMock())
    triggers = sorted(str(j.trigger) for j in s.get_jobs())
    assert triggers == ["cron[hour='18', minute='0']", "cron[hour='9', minute='0']"]
    assert all(str(j.trigger.timezone) == "Asia/Kolkata" for j in s.get_jobs())

async def test_one_failing_saved_search_does_not_stop_the_rest(...): ...
async def test_saved_search_with_nothing_new_sends_nothing(...): ...
```
- [ ] **Step 2:** Run. Expected: FAIL. **Step 3:** Implement; `run_forever` starts the scheduler next to `poll_updates` and shuts it down on stop. **Step 4:** Run. Expected: PASS.
- [ ] **Step 5: Manual check.** `uv run jobagents run`; on Telegram: `/find backend node pune` → results; `/save` → saved; `/searches` → listed; `/status` → spend shown. Temporarily set a saved-search time two minutes ahead in `config/local/profile.yaml` → the results arrive on their own; set it back.
- [ ] **Step 6:** `uv run poe check`; commit: `feat: saved searches run at 09:00 and 18:00 IST`

**M1 ends here: open the PR for `feat/v4-m1`.**
