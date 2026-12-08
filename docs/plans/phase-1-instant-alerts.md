# Phase 1 — Instant Job Alerts: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A new job posted at a watchlist company reaches the user's phone (Telegram) within 5 minutes. It runs 24/7 on AWS serverless, inside the free allowances, and is deployed by GitHub Actions.

**Architecture:**
1. An EventBridge schedule triggers a dispatcher Lambda, which puts company batches on an SQS scan queue.
2. A scanner Lambda reads each company's hiring-platform JSON feed with async httpx. It diffs the result against a per-company snapshot in DynamoDB and puts new jobs on an SQS new-jobs queue.
3. An alerter Lambda applies a no-LLM fast filter (rules + local embeddings). Strong matches go out as an instant Telegram alert; weaker ones go into a digest.
4. A webhook Lambda handles the Telegram buttons, and a digest Lambda sends the twice-daily summary.

**Tech Stack:**
- Python 3.12, uv, httpx, Pydantic v2, pydantic-settings, PyYAML, boto3, fastembed (`BAAI/bge-small-en-v1.5`), numpy
- Tests and lint: pytest, pytest-asyncio, respx, moto, ruff, mypy
- Docker (AWS Lambda Python 3.12 arm64 base image)
- Terraform ≥ 1.10, AWS provider ~> 6.0
- GitHub Actions (OIDC)

**Spec:** `docs/architecture/design.md` (v3). This plan covers spec §11 Phase 1.

**Plan series:**
- **This plan:** Phase 1.
- **Later plans:** each phase after this gets its own plan, written once Phase 1 is live (2 match + tailor, 3 people + approvals, 4 close the loop, 5 show it, 6 optional PC Applier).
- **One change from the spec:** the *fact bank from your resumes* moves from Phase 1 to Plan 2, the first phase that uses it. Phase 1's filter uses the plain resume text.

## Repository Layout

The package is layered (full rules: `docs/architecture/project-structure.md`); `uv run lint-imports` fails CI if a lower layer imports a higher one.

| Package | Phase 1 modules |
|---|---|
| `domain/` | `models.py`, `profile.py`, `location.py`, `textparse.py` |
| `core/` | `settings.py`, `metrics.py` |
| `integrations/` | `aws.py`, `telegram.py` (TelegramClient, set_webhook) |
| `storage/` | `config.py` (load_profile/companies/resumes), `snapshot.py`, `alertstore.py` |
| `ml/` | `embeddings.py` |
| `ingestion/` | `connectors/`, `ats_detect.py`, `dispatch.py`, `scanner.py` |
| `alerts/` | `fastfilter.py`, `formatting.py` |
| `handlers/` | `dispatcher.py`, `scanner.py`, `alerter.py`, `digest.py`, `telegram_webhook.py` |

Tests: `tests/unit/<package>/…` for one module at a time, `tests/integration/handlers/…` for Lambda handlers end to end. Run everything CI runs with `uv run poe check`. Scripts in `scripts/` are thin CLIs over package code.

## Global Constraints

- Python 3.12; dependencies managed with `uv` (`pyproject.toml` + `uv.lock`); package name `jobagents`, src layout, layered as above.
- AWS region `ap-south-1`. All Lambdas: container image, `arm64`, **not attached to any VPC**.
- No LLM calls anywhere in Phase 1.
- DynamoDB uses PROVISIONED capacity only: prod table 10 RCU / 10 WCU, staging 2 / 2 (total ≤ 25 = always-free). TTL attribute `expires_at`.
- CloudWatch log retention: 7 days for every log group.
- **Secrets:** SSM Parameter Store SecureString only (standard tier); never in git, Terraform state values, or images. No Secrets Manager.
- **Personal config** (profile, company list, resumes) lives only in the private S3 config bucket and in the git-ignored `config/local/`, never in the repo. Only `config/examples/` is committed.
- **Polling cadence:** watchlist tier every 3 minutes; normal tier every 30 minutes.
- **Quiet hours** 23:00–07:00 Asia/Kolkata: instant alerts become digest items. Digests are sent at 07:30 and 19:00 Asia/Kolkata.
- The first scan of a company is a **silent baseline** (no alerts). Seen job ids are remembered for **45 days** after they were last listed.
- The Telegram bot acts only for the configured chat id, and the webhook requires the `X-Telegram-Bot-Api-Secret-Token` header.
- **Never create:** NAT Gateway, load balancers, EKS, RDS, Elastic/public IPs, Secrets Manager secrets, GPU instances.
- **Budgets:** AWS Budgets alerts at $5 and $10 per month (prod stack only).
- **HTTP client:** timeout 10 s; User-Agent `job-agents/0.1 (personal job alerts)`; max 10 concurrent requests per scanner invocation.
- **Commits:** every commit message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A newly added company floods the phone** with all its existing jobs. Expected: the first scan alerts nothing (Task 7 `test_first_record_is_silent_baseline`, Task 8 `test_baseline_scan_emits_nothing`).
2. **The same job arrives twice** (SQS redelivery or Lambda retry). Expected: exactly one Telegram alert (Task 12 `test_duplicate_record_alerts_once`).
3. **One company's feed returns 404, 500, a timeout or bad JSON.** Expected: the other companies in the batch are still scanned, the error is logged, and nothing is lost (Task 8 `test_one_failing_company_does_not_block_others`).
4. **Messy locations** ("Bengaluru, Karnataka, India", "Hyderabad/Secunderabad", "Remote - India", Workday's "2 Locations"). Expected: target cities are recognised, and "N Locations" is kept only when the company has an office in a target city (Task 2 `test_match_city`, Task 8 `test_multiple_locations_kept_only_for_target_offices`).
5. **A job that drops off a board and comes back** (pagination window or a repost). Expected: no second alert within 45 days (Task 7 `test_reappearing_job_within_45_days_is_not_new`).

---

### Task 1: Project skeleton, domain models, settings, CI

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `README.md`, `src/jobagents/__init__.py`, `src/jobagents/domain/models.py`, `src/jobagents/core/settings.py`, `.github/workflows/ci.yml`
- Test: `tests/unit/domain/test_models.py`, `tests/conftest.py`

**Interfaces:**
- Produces:
  - `AtsName = Literal["greenhouse", "lever", "ashby", "smartrecruiters", "workday"]`
  - `Company(id: str, name: str, ats: AtsName, board: str, cities: list[str], tier: Literal["watchlist", "normal"], search: str = "")`. `id` is a slug of at most 50 chars (`Field(max_length=50)`), so `watch:{id}` fits in Telegram's 64-byte callback data.
  - `RawJob(external_id: str, title: str, location_text: str, url: str, posted_at: datetime | None, description: str = "")`. `description` is truncated to 4000 chars by a validator.
  - `Job(RawJob)` + `company_id: str, company_name: str, source: AtsName, city: str, first_seen_at: datetime`. Properties: `key -> str` (`f"{company_id}:{external_id}"`) and `key_hash -> str` (`blake2b(key, digest_size=8).hexdigest()`, 16 hex chars).
  - `AlertDecision(level: Literal["instant", "digest", "drop"], reason: str, similarity: float, best_resume: str | None)`
  - `Settings` (pydantic-settings, env prefix `JA_`). All str fields default `""`: `env, state_table, scan_queue_url, newjobs_queue_url, config_uri, telegram_token_param, telegram_chat_id_param, telegram_secret_param`. Also `dry_run: bool = True` and `model_dir: str = "/opt/models"`.

> **Setup already did:** Step 1 and Step 6, plus `README.md`, `src/jobagents/__init__.py` (`__version__`), every package's `__init__.py`, `tests/conftest.py` (with a `load_fixture` fixture) and `tests/unit/test_package.py`. Task 1 starts at Step 2.

- [x] **Step 1: Init the repo and the uv project** *(done in project setup)*

Run: `git init` then `uv init --package --name jobagents --python 3.12`. Add runtime deps: `uv add httpx pydantic pydantic-settings pyyaml boto3 fastembed numpy`. Add dev deps: `uv add --dev pytest pytest-asyncio respx "moto[dynamodb,s3,sqs,ssm]" ruff mypy`.
- In `pyproject.toml`: pytest `asyncio_mode = "auto"`, `markers = ["slow: needs model download"]`, `addopts = "-m 'not slow'"`; ruff line-length 100.
- `.gitignore`: `config/local/`, `.env`, `.venv/`, `.terraform/`, `*.tfstate*`, `build/`.

- [ ] **Step 2: Write the failing tests**

```python
# tests/unit/domain/test_models.py
def test_job_key_and_hash_are_stable(make_job):
    j = make_job()
    assert j.key == "acme:123"
    assert len(j.key_hash) == 16 and j.key_hash == make_job().key_hash

def test_description_truncated_to_4000_chars(make_job):
    assert len(make_job(description="x" * 5000).description) == 4000

def test_company_rejects_unknown_ats():
    with pytest.raises(ValidationError):
        Company(id="a", name="A", ats="taleo", board="b", cities=["pune"], tier="normal")

def test_settings_read_env_and_default_to_dry_run(monkeypatch):
    monkeypatch.setenv("JA_STATE_TABLE", "t")
    s = Settings()
    assert s.state_table == "t" and s.dry_run is True
```
`tests/conftest.py` defines a `make_job(**overrides)` fixture with these defaults: `company_id="acme"`, `company_name="Acme"`, `source="greenhouse"`, `external_id="123"`, `title="Backend Engineer"`, `location_text="Pune, India"`, `url="https://example.com/1"`, `posted_at=None`, `description="Python FastAPI AWS"`, `city="pune"`, `first_seen_at=datetime(2026, 12, 7, tzinfo=UTC)`.

- [ ] **Step 3: Run to verify they fail**

Run: `uv run pytest tests/unit/domain/test_models.py -v` — Expected: FAIL (`ModuleNotFoundError: jobagents.domain.models`).

- [ ] **Step 4: Implement `models.py` and `settings.py` per the Interfaces block**

- [ ] **Step 5: Run the tests; they pass**

Run: `uv run pytest -v` — Expected: 4 passed.

- [x] **Step 6: Add CI** *(done in project setup)*

`.github/workflows/ci.yml`: on `pull_request` and `push`. It runs `astral-sh/setup-uv`, then `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run pytest`. Verify locally that all four commands exit 0.

- [ ] **Step 7: Commit** — `git add -A && git commit -m "feat: project skeleton, domain models, settings, CI"`

---

### Task 2: Location and text parsing

**Files:**
- Create: `src/jobagents/domain/location.py`, `src/jobagents/domain/textparse.py`
- Test: `tests/unit/domain/test_location.py`, `tests/unit/domain/test_textparse.py`

**Interfaces:**
- Produces:
  - `match_city(location_text: str, targets: list[str], include_remote_india: bool) -> str | None` returns a canonical target city, `"remote-india"`, `"multiple"` (text matches `^\d+ Locations$`), or `None`.
  - Aliases, word-boundary, case-insensitive: `bangalore: [bangalore, bengaluru, blr]`, `pune: [pune]`, `hyderabad: [hyderabad, secunderabad, hyd]`. `remote-india` = the text contains both `remote` and `india`.
  - `parse_min_years(text: str) -> int | None` returns the largest of the minimum-years requirements found, ignoring values > 20.
  - `html_to_text(html: str) -> str`: unescape → strip tags → unescape → collapse whitespace.
  - `parse_workday_posted(text: str, now: datetime) -> datetime | None`: "Posted Today" → `now`; "Posted Yesterday" → now − 1 day; "Posted N Days Ago" → now − N days; "Posted 30+ Days Ago" → now − 30 days; else `None`.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("text,remote,expected", [
    ("Bengaluru, Karnataka, India", False, "bangalore"),
    ("Pune, Maharashtra", False, "pune"),
    ("Hyderabad/Secunderabad", False, "hyderabad"),
    ("Bangalore; Chennai", False, "bangalore"),
    ("Mumbai, India", False, None),
    ("Remote - India", True, "remote-india"),
    ("Remote - India", False, None),
    ("Remote", True, None),
    ("2 Locations", False, "multiple"),
])
def test_match_city(text, remote, expected):
    assert match_city(text, ["pune", "bangalore", "hyderabad"], remote) == expected

@pytest.mark.parametrize("text,expected", [
    ("3+ years of experience", 3), ("3-5 years", 3), ("3 to 5 years", 3),
    ("minimum 4 years", 4), ("at least 2 yrs Python; 6+ years overall", 6),
    ("no experience mentioned", None), ("founded 25+ years ago", None),
])
def test_parse_min_years(text, expected):
    assert parse_min_years(text) == expected

def test_html_to_text_handles_greenhouse_double_escaping():
    assert html_to_text("&lt;p&gt;Build &amp;amp; ship&lt;/p&gt;&lt;p&gt;fast&lt;/p&gt;") == "Build & ship fast"

def test_parse_workday_posted():
    now = datetime(2026, 12, 7, 12, tzinfo=UTC)
    assert parse_workday_posted("Posted Today", now) == now
    assert parse_workday_posted("Posted 3 Days Ago", now) == now - timedelta(days=3)
    assert parse_workday_posted("Posted 30+ Days Ago", now) == now - timedelta(days=30)
    assert parse_workday_posted("soon", now) is None
```

- [ ] **Step 2: Run to verify they fail** — `uv run pytest tests/unit/domain/test_location.py tests/unit/domain/test_textparse.py -v` → FAIL (import error).
- [ ] **Step 3: Implement the four functions per the Interfaces block** (regex only, no new deps).
- [ ] **Step 4: Run them; they pass** — Expected: all parametrized cases pass.
- [ ] **Step 5: Commit** — `git commit -am "feat: location matching and JD text parsing"` (after `git add` of the new files).

---

### Task 3: Config loading (local path or S3)

**Files:**
- Create: `src/jobagents/domain/profile.py`, `src/jobagents/storage/config.py`, `src/jobagents/integrations/aws.py`, `config/examples/profile.yaml`, `config/examples/companies.csv`, `config/examples/resumes/backend.txt`
- Test: `tests/unit/storage/test_config.py`

**Interfaces:**
- Produces:
  - `aws.read_text(uri: str) -> str`: a local path, or `s3://bucket/key`.
  - `aws.dynamo_table(name: str)`: a boto3 Table resource.
  - `aws.sqs_client()`
  - `aws.get_param(name: str) -> str`: SSM `WithDecryption=True`, cached per name.
  - `Profile` fields (in `domain/profile.py`; pure model, no I/O):
    - `target_cities: list[str] = ["pune","bangalore","hyderabad"]`
    - `include_remote_india: bool = False`
    - `title_include: list[str]`, `title_exclude: list[str]`
    - `my_years: float` (decimals like 3.5 allowed), `max_years_gap: int = 2`
    - `instant_min_similarity: float = 0.60`, `digest_min_similarity: float = 0.45`
    - `timezone: str = "Asia/Kolkata"`, `quiet_start: time = time(23,0)`, `quiet_end: time = time(7,0)`
    - `resumes: dict[str, str]` (name → path relative to the config root)
  - `storage.config.load_profile(config_uri: str) -> Profile` reads `{config_uri}/profile.yaml`.
  - `storage.config.load_companies(config_uri: str) -> list[Company]` reads `{config_uri}/companies.csv`. Columns: `id,name,ats,board,cities,tier,search`; `cities` is `;`-separated.
  - `storage.config.load_resumes(config_uri: str, profile: Profile) -> dict[str, str]`

- [ ] **Step 1: Write the failing tests**

```python
def test_example_config_loads():
    p = load_profile("config/examples")
    assert p.target_cities == ["pune", "bangalore", "hyderabad"]
    cs = load_companies("config/examples")
    assert {c.ats for c in cs} >= {"greenhouse", "workday"}
    assert all(r.strip() for r in load_resumes("config/examples", p).values())

@mock_aws
def test_config_loads_from_s3():
    s3 = boto3.client("s3", region_name="ap-south-1")
    s3.create_bucket(Bucket="cfg", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
    s3.put_object(Bucket="cfg", Key="p/profile.yaml", Body=Path("config/examples/profile.yaml").read_bytes())
    assert load_profile("s3://cfg/p").my_years == 3
```

- [ ] **Step 2: Run to verify they fail** — `uv run pytest tests/unit/storage/test_config.py -v` → FAIL.
- [x] **Step 3: Write the example files.** *(done in project setup: Databricks on Greenhouse, NVIDIA on Workday)*
  - `config/examples/profile.yaml`: `my_years: 3`, `title_include: [python, backend, "ai engineer", "ml engineer", genai, llm]`, `title_exclude: [intern, principal, director, sales, "android", "ios"]`, `resumes: {backend: resumes/backend.txt}`.
  - `config/examples/companies.csv`: 1 greenhouse row and 1 workday row, using public boards.
- [ ] **Step 4: Implement `aws.py` and `config.py` per the Interfaces block.**
- [ ] **Step 5: Run them; they pass** — Expected: 2 passed.
- [ ] **Step 6: Commit** — `git commit -m "feat: profile/company/resume config from local or S3"`

---

### Task 4: Connector framework + Greenhouse + Lever

**Files:**
- Create: `src/jobagents/ingestion/connectors/__init__.py`, `src/jobagents/ingestion/connectors/base.py`, `src/jobagents/ingestion/connectors/greenhouse.py`, `src/jobagents/ingestion/connectors/lever.py`
- Test: `tests/unit/ingestion/connectors/test_greenhouse.py`, `tests/unit/ingestion/connectors/test_lever.py`, `tests/fixtures/greenhouse_jobs.json`, `tests/fixtures/lever_postings.json`

**Interfaces:**
- Consumes: `Company`, `RawJob`, `html_to_text`
- Produces:
  - `Connector` Protocol: `async fetch(self, company: Company, client: httpx.AsyncClient) -> list[RawJob]`
  - `make_client() -> httpx.AsyncClient` (timeout 10 s, the User-Agent from Global Constraints, `follow_redirects=True`)
  - `get_connector(ats: AtsName) -> Connector`. It raises `KeyError` for unknown names.
- **Greenhouse:** `GET https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true` → `jobs[]`.
  - `external_id = str(id)`
  - `title`
  - `location_text = location.name`
  - `url = absolute_url`
  - `posted_at = first_published or updated_at` (ISO)
  - `description = html_to_text(content)`
- **Lever:** `GET https://api.lever.co/v0/postings/{board}?mode=json` → list.
  - `external_id = id`
  - `title = text`
  - `location_text = "; ".join(categories.allLocations)`, falling back to `categories.location`
  - `url = hostedUrl`
  - `posted_at = createdAt` (epoch ms, UTC)
  - `description = descriptionPlain`

- [ ] **Step 1: Write the fixtures and failing tests.** Each fixture has 2 jobs; the second Greenhouse job has no `first_published`.

```python
@respx.mock
async def test_greenhouse_maps_fields(company_factory, load_fixture):
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs",
              params={"content": "true"}).respond(json=load_fixture("greenhouse_jobs.json"))
    async with make_client() as c:
        jobs = await get_connector("greenhouse").fetch(company_factory("greenhouse", "acme"), c)
    assert [j.external_id for j in jobs] == ["4001", "4002"]
    assert jobs[0].location_text == "Pune, India"
    assert jobs[0].posted_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert jobs[1].posted_at == datetime(2026, 12, 5, 9, 0, tzinfo=UTC)  # from updated_at
    assert "Build & ship" in jobs[0].description

@respx.mock
async def test_lever_uses_all_locations_and_epoch_ms(company_factory):
    ...
    assert jobs[0].location_text == "Bengaluru; Pune"
    assert jobs[0].posted_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
```
Add a `company_factory(ats, board, cities=["pune"], tier="watchlist", search="")` fixture to `tests/conftest.py`.

- [ ] **Step 2: Run to verify they fail** — `uv run pytest tests/unit/ingestion/connectors -v` → FAIL.
- [ ] **Step 3: Implement `base.py`, `greenhouse.py`, `lever.py`, and the registry in `__init__.py`.**
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: connector framework with Greenhouse and Lever"`

---

### Task 5: Ashby, SmartRecruiters, Workday connectors

**Files:**
- Create: `src/jobagents/ingestion/connectors/ashby.py`, `src/jobagents/ingestion/connectors/smartrecruiters.py`, `src/jobagents/ingestion/connectors/workday.py`
- Test: `tests/unit/ingestion/connectors/test_ashby.py`, `test_smartrecruiters.py`, `test_workday.py`, plus fixtures

**Interfaces:**
- Consumes: Task 4 `Connector`, `get_connector`, `parse_workday_posted`
- Produces: registry entries `ashby`, `smartrecruiters`, `workday`. `WORKDAY_MAX_PAGES = 5`.
- **Ashby:** `GET https://api.ashbyhq.com/posting-api/job-board/{board}` → `jobs[]`.
  - `id`, `title`
  - `location_text = "; ".join([location] + [s.location for s in secondaryLocations])`
  - `url = jobUrl`
  - `posted_at = publishedAt`
  - `description = descriptionPlain`
- **SmartRecruiters:** `GET https://api.smartrecruiters.com/v1/companies/{board}/postings?limit=100&offset={n}` → `content[]`. Page until `offset + 100 >= totalFound`.
  - `id`
  - `title = name`
  - `location_text = f"{city}, {country}"`, or `f"Remote - {country}"` when `location.remote`
  - `url = f"https://jobs.smartrecruiters.com/{board}/{id}"`
  - `posted_at = releasedDate`
  - `description = ""`
- **Workday:** `board` is `"{host}|{site}"` and the tenant is the first label of `host`. `POST https://{host}/wday/cxs/{tenant}/{site}/jobs` with JSON `{"appliedFacets": {}, "limit": 20, "offset": n, "searchText": company.search}` → `jobPostings[]`. Stop when `offset >= total` or after `WORKDAY_MAX_PAGES` pages.
  - `external_id = externalPath`
  - `title`
  - `location_text = locationsText`
  - `url = f"https://{host}/{site}{externalPath}"`
  - `posted_at = parse_workday_posted(postedOn, now)`

- [ ] **Step 1: Write the failing tests**

```python
@respx.mock
async def test_smartrecruiters_pages_until_total(company_factory): ...  # total 150 → 2 GETs, 150 jobs
@respx.mock
async def test_smartrecruiters_remote_location(company_factory): ...    # "Remote - India"
@respx.mock
async def test_workday_stops_after_max_pages(company_factory):
    route = respx.post("https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/jobs") \
        .respond(json={"total": 500, "jobPostings": [...20 items...]})
    ...
    assert route.call_count == 5 and len(jobs) == 100
@respx.mock
async def test_ashby_joins_secondary_locations(company_factory): ...    # "Pune; Bengaluru"
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement the three connectors.**
- [ ] **Step 4: Run them; they pass** — `uv run pytest tests/unit/ingestion/connectors -v`.
- [ ] **Step 5: Commit** — `git commit -m "feat: Ashby, SmartRecruiters, Workday connectors"`

---

### Task 6: Hiring-platform detection + company list builder

**Files:**
- Create: `src/jobagents/ingestion/ats_detect.py`, `scripts/build_companies.py`
- Test: `tests/unit/ingestion/test_ats_detect.py`

**Interfaces:**
- Produces:
  - `detect_ats(url: str) -> tuple[AtsName, str] | None`
  - `build_rows(rows: list[dict]) -> tuple[list[Company], list[dict]]`: input columns `name,careers_url,cities,tier`; returns `(companies, unsupported)`. `id` = slug of `name`.
  - Script usage: `uv run python scripts/build_companies.py INPUT.csv OUTPUT.csv`. It writes the companies CSV and prints one `unsupported: {name} {url}` line per unsupported company to stderr.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("url,expected", [
    ("https://boards.greenhouse.io/acme", ("greenhouse", "acme")),
    ("https://job-boards.greenhouse.io/acme/jobs/123", ("greenhouse", "acme")),
    ("https://jobs.lever.co/acme", ("lever", "acme")),
    ("https://jobs.ashbyhq.com/acme", ("ashby", "acme")),
    ("https://careers.smartrecruiters.com/AcmeInc", ("smartrecruiters", "AcmeInc")),
    ("https://acme.wd5.myworkdayjobs.com/en-US/External", ("workday", "acme.wd5.myworkdayjobs.com|External")),
    ("https://acme.wd1.myworkdayjobs.com/Careers/job/x", ("workday", "acme.wd1.myworkdayjobs.com|Careers")),
    ("https://acme.com/careers", None),
])
def test_detect_ats(url, expected):
    assert detect_ats(url) == expected

def test_build_rows_splits_unsupported():
    cs, bad = build_rows([{"name": "Acme Corp", "careers_url": "https://jobs.lever.co/acme",
                           "cities": "pune;bangalore", "tier": "watchlist"},
                          {"name": "Zed", "careers_url": "https://zed.com/jobs",
                           "cities": "pune", "tier": "normal"}])
    assert cs[0].id == "acme-corp" and cs[0].cities == ["pune", "bangalore"]
    assert bad[0]["name"] == "Zed"
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `detect_ats` (urllib.parse + host/path rules) and `build_rows`, both in `ingestion/ats_detect.py`; `scripts/build_companies.py` is a thin CLI around them.**
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: ATS detection and company list builder"`

---

### Task 7: Snapshot store (de-duplication, baseline, 45-day memory)

**Files:**
- Create: `src/jobagents/storage/snapshot.py`
- Test: `tests/unit/storage/test_snapshot.py` (plus a moto `state_table` fixture in `conftest.py`: table with `pk`/`sk` string keys, provisioned 5/5)

**Interfaces:**
- Consumes: `aws.dynamo_table`
- Produces:
  - `SnapshotResult(new_ids: list[str], baseline: bool)`
  - `SnapshotStore(table)`
  - `SnapshotStore.record(company_id: str, job_ids: list[str], today: date) -> SnapshotResult`
  - `SnapshotStore.forget(company_id: str, job_id: str) -> None`: an ops/testing helper. It removes the id from SEEN and sets META `list_hash` to `"forgotten"`, so the next `record` re-reads SEEN and reports the job as new.
- **Layout:**
  - Item `pk=COMPANY#{id}, sk=META` holds `list_hash` (sha1 of the sorted ids).
  - Item `pk=COMPANY#{id}, sk=SEEN` holds `seen`, a map of `blake2b(id, 8).hex → last-listed epoch day`.
- **Algorithm:**
  1. Read META. If the hash is unchanged, return no new ids and read nothing else.
  2. Otherwise read SEEN, compute new = ids not in `seen`, set every currently listed id's day to `today`, and prune entries older than 45 days.
  3. Write SEEN, then META.
  4. If there was no META item: write both and return `baseline=True` with no new ids.

- [ ] **Step 1: Write the failing tests**

```python
def test_first_record_is_silent_baseline(state_table):
    r = SnapshotStore(state_table).record("acme", ["a", "b"], D0)
    assert r.baseline is True and r.new_ids == []

def test_new_id_is_reported_once(state_table):
    s = SnapshotStore(state_table); s.record("acme", ["a"], D0)
    assert s.record("acme", ["a", "b"], D0).new_ids == ["b"]
    assert s.record("acme", ["a", "b"], D0).new_ids == []

def test_reappearing_job_within_45_days_is_not_new(state_table):
    s = SnapshotStore(state_table); s.record("acme", ["a", "b"], D0)
    s.record("acme", ["a"], D0 + timedelta(days=1))
    assert s.record("acme", ["a", "b"], D0 + timedelta(days=40)).new_ids == []

def test_reappearing_after_45_days_is_new(state_table):
    s = SnapshotStore(state_table); s.record("acme", ["a", "b"], D0)
    s.record("acme", ["a"], D0 + timedelta(days=1))
    assert s.record("acme", ["a", "b"], D0 + timedelta(days=47)).new_ids == ["b"]

def test_forget_makes_job_new_again(state_table):
    s = SnapshotStore(state_table); s.record("acme", ["a", "b"], D0)
    s.forget("acme", "b")
    assert s.record("acme", ["a", "b"], D0).new_ids == ["b"]
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `SnapshotStore` per the algorithm.**
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: DynamoDB snapshot store with baseline and 45-day memory"`

---

### Task 8: Scanner (batch scan + Lambda handler)

**Files:**
- Create: `src/jobagents/ingestion/scanner.py`, `src/jobagents/handlers/__init__.py`, `src/jobagents/handlers/scanner.py`
- Test: `tests/unit/ingestion/test_scanner.py` (`scan_batch`), `tests/integration/handlers/test_scanner.py` (the handler)

**Interfaces:**
- Consumes: `get_connector`, `make_client`, `match_city`, `SnapshotStore`, `load_profile`, `load_companies`, `Settings`, `aws.sqs_client`
- Produces:
  - `ScanReport(new_jobs: list[Job], errors: dict[str, str])`
  - `scan_batch(companies: list[Company], profile: Profile, store: SnapshotStore, now: datetime, client: httpx.AsyncClient | None = None) -> ScanReport`. It fetches with an `asyncio.Semaphore(10)` and catches every exception per company into `errors[company.id]`.
  - **Per company:** keep a job if `match_city(...)` returns a target city or `"remote-india"`, or if it returns `"multiple"` and the company's `cities` intersect `profile.target_cities`. Then `store.record(company.id, kept_ids, now.date())`, and build `Job` objects for the new ids (`source=company.ats`, `first_seen_at=now`).
  - Add a `profile` fixture to `tests/conftest.py`: `Profile(title_include=["python"], title_exclude=["intern"], my_years=3, resumes={})`.
  - `handlers.scanner.handler(event, context) -> {"batchItemFailures": [...]}`
    - SQS record body: `{"company_ids": [...], "tier": "..."}`. Unknown ids are logged and skipped.
    - New jobs go to `newjobs_queue_url` with `send_message_batch` in chunks of 10 (body = `job.model_dump_json()`).
    - Config is loaded once per warm container from `Settings().config_uri`.
    - It logs one JSON line per batch: `{"scanned": n, "new": k, "errors": {...}}`.

- [ ] **Step 1: Write the failing tests** (use a `FakeConnector` registered via `monkeypatch` on the registry)

```python
async def test_baseline_scan_emits_nothing(state_table, profile, company_factory): ...
async def test_second_scan_emits_only_new_target_city_jobs(...):   # Mumbai job dropped, Pune job new
async def test_multiple_locations_kept_only_for_target_offices(...):  # cities=["pune"] kept; cities=["mumbai"] dropped
async def test_one_failing_company_does_not_block_others(...):
    report = await scan_batch([bad, good], ...)
    assert "bad" in report.errors and [j.company_id for j in report.new_jobs] == ["good"]
@mock_aws
def test_handler_sends_new_jobs_to_queue(...):  # 12 new jobs → 2 send_message_batch calls; queue has 12 messages
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `scan_batch` and the handler** (`asyncio.run` inside the handler).
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: scanner batch scan and Lambda handler"`

---

### Task 9: Alert store (idempotency, digest, watch overrides, skips)

**Files:**
- Create: `src/jobagents/storage/alertstore.py`
- Test: `tests/unit/storage/test_alertstore.py`

**Interfaces:**
- Produces `AlertStore(table)` with:
  - `claim_alert(job_hash: str, now: datetime) -> bool`: conditional put `pk=ALERT#{hash}, sk=ALERT`, `attribute_not_exists(pk)`, TTL now + 45 days. Returns `False` if the item already exists.
  - `release_alert(job_hash: str) -> None`
  - `add_digest(job: Job, decision: AlertDecision, now: datetime) -> None`: `pk=DIGEST, sk=f"{now.isoformat()}#{job.key_hash}"`, holding the job + decision JSON, TTL 3 days.
  - `pop_digest() -> list[tuple[Job, AlertDecision]]`: query `pk=DIGEST`, delete the returned items, return them sorted by `similarity` descending.
  - `add_watch(company_id: str) -> None` / `watch_overrides() -> set[str]`: item `pk=CONFIG, sk=WATCH`, string set `ids`.
  - `record_skip(job_hash: str, now: datetime) -> None`: `pk=SKIP#{hash}, sk=SKIP`, TTL 365 days.

- [ ] **Step 1: Write the failing tests**

```python
def test_claim_alert_only_once(state_table):
    s = AlertStore(state_table)
    assert s.claim_alert("h1", NOW) is True and s.claim_alert("h1", NOW) is False

def test_release_allows_reclaim(state_table): ...
def test_digest_pop_returns_sorted_and_empties(state_table, make_job): ...  # sims 0.5, 0.7 → [0.7, 0.5]; second pop → []
def test_watch_overrides_roundtrip(state_table): ...                         # add "acme","zed" → {"acme","zed"}
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `AlertStore`.**
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: alert store for idempotency, digest, watch, skips"`

---

### Task 10: Dispatcher (tiers + batching)

**Files:**
- Create: `src/jobagents/ingestion/dispatch.py`, `src/jobagents/handlers/dispatcher.py`
- Test: `tests/unit/ingestion/test_dispatch.py` (`select_companies`, `batch_ids`), `tests/integration/handlers/test_dispatcher.py` (the handler)

**Interfaces:**
- Consumes: `load_companies`, `AlertStore.watch_overrides`, `Settings`, `aws.sqs_client`
- Produces:
  - `select_companies(companies: list[Company], tier: Literal["watchlist", "normal"], overrides: set[str]) -> list[Company]`. Override ids count as watchlist and are excluded from normal.
  - `batch_ids(companies: list[Company], size: int = 25) -> list[list[str]]`
  - `handlers.dispatcher.handler(event: {"tier": ...}, context) -> {"batches": int}`: sends one SQS message per batch to `scan_queue_url`. If `companies.csv` is missing from the config bucket (a fresh prod stack before you sync your config), it logs `config missing` and returns `{"batches": 0}` without raising.

- [ ] **Step 1: Write the failing tests**

```python
def test_overrides_move_company_to_watchlist(company_factory): ...
def test_batch_ids_chunks_by_25(company_factory):
    assert [len(b) for b in batch_ids([company_factory(...)] * 60)] == [25, 25, 10]
@mock_aws
def test_handler_enqueues_batches(...): ...  # 30 watchlist companies → {"batches": 2}, 2 messages on queue
@mock_aws
def test_handler_without_config_enqueues_nothing(...): ...  # empty bucket → {"batches": 0}, no exception
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: dispatcher with watchlist tiers and batching"`

---

### Task 11: Fast filter (rules + embeddings + quiet hours)

**Files:**
- Create: `src/jobagents/ml/embeddings.py`, `src/jobagents/alerts/fastfilter.py`
- Test: `tests/unit/alerts/test_fastfilter.py`, `tests/unit/ml/test_embeddings.py`

**Interfaces:**
- Consumes: `Profile`, `Job`, `AlertDecision`, `parse_min_years`
- Produces:
  - `Embedder` Protocol: `embed(texts: list[str]) -> np.ndarray`. Rows are L2-normalised.
  - `FastEmbedder(model_dir: str)`: fastembed `TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir=model_dir)`.
  - `in_quiet_hours(now: datetime, profile: Profile) -> bool`: the window wraps midnight, evaluated in `profile.timezone`.
  - `FastFilter(profile: Profile, resumes: dict[str, str], embedder: Embedder)`. Resume vectors are computed once in `__init__`.
  - `FastFilter.decide(job: Job, now: datetime) -> AlertDecision`. Rules apply in this order, and the first match wins:
    1. `job.city` is empty → `drop` ("location")
    2. Any `title_exclude` term appears in the lowercased title → `drop` ("excluded title")
    3. `parse_min_years(description) > my_years + max_years_gap` → `drop` ("experience")
    4. Compute `sim = max cosine(job text, each resume)`, where job text = `title + "\n" + description[:1000]`. `best_resume` is the argmax.
    5. `sim >= instant_min_similarity` and a `title_include` term is in the title → `instant`
    6. `sim >= digest_min_similarity` → `digest`
    7. Otherwise → `drop` ("low similarity")
    8. Finally, if the result is `instant` and `in_quiet_hours` → `digest` with reason "quiet hours".

- [ ] **Step 1: Write the failing tests.** Use a `FakeEmbedder` that hashes words into 64 dims and L2-normalises. The test profile uses instant 0.6 and digest 0.3; resumes are `{"backend": "python backend fastapi aws", "data": "sql spark airflow"}`.

```python
def test_strong_backend_match_is_instant(...):
    d = f.decide(make_job(title="Python Backend Engineer", description="fastapi aws"), DAY_NOON_IST)
    assert d.level == "instant" and d.best_resume == "backend"
def test_excluded_title_dropped(...):        # "Backend Intern" → drop, reason "excluded title"
def test_too_senior_dropped(...):            # description "10+ years" with my_years 3 → drop "experience"
def test_no_include_keyword_goes_to_digest(...):
def test_quiet_hours_downgrades_instant(...):  # 23:30 IST → digest, reason "quiet hours"
def test_quiet_hours_wraps_midnight():       # 06:59 IST True, 07:00 IST False, 22:59 IST False
```
`tests/unit/ml/test_embeddings.py` (`@pytest.mark.slow`): with the real `FastEmbedder`, a "Senior Python Backend Engineer, FastAPI, AWS" job is closer to the backend resume text than to "Android Kotlin mobile developer".

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `embeddings.py` and `fastfilter.py`.**
- [ ] **Step 4: Run them; they pass** — `uv run pytest tests/unit/alerts/test_fastfilter.py -v`, then `uv run pytest -m slow -v` once locally (it downloads the model).
- [ ] **Step 5: Commit** — `git commit -m "feat: fast filter with rules, embeddings, quiet hours"`

---

### Task 12: Telegram client, alert formatting, alerter handler, metrics

**Files:**
- Create: `src/jobagents/alerts/formatting.py` (`format_job_alert`, `format_digest`), `src/jobagents/integrations/telegram.py` (`TelegramClient`), `src/jobagents/core/metrics.py`, `src/jobagents/handlers/alerter.py`
- Test: `tests/unit/alerts/test_formatting.py`, `tests/unit/integrations/test_telegram.py`, `tests/integration/handlers/test_alerter.py`

**Interfaces:**
- Consumes: `FastFilter`, `FastEmbedder`, `AlertStore`, `load_profile`, `load_resumes`, `aws.get_param`, `Settings`
- Produces:
  - `format_job_alert(job: Job, decision: AlertDecision, now: datetime) -> tuple[str, dict]`
    - HTML text, every job field escaped with `html.escape`.
    - Layout: `🆕 <b>{title}</b>`, then `{company} · {City}`, then `posted {age}`, or `found just now` if `posted_at` is None.
    - Resume line: `resume: {best_resume} · match {similarity:.0%}`
    - `reply_markup`: `inline_keyboard` = `[[{"text": "Open", "url": job.url}], [{"text": "Skip", "callback_data": f"skip:{job.key_hash}"}, {"text": "Watch company", "callback_data": f"watch:{job.company_id}"}]]`
  - `format_digest(items: list[tuple[Job, AlertDecision]], now: datetime) -> str`: top 20 lines `• <a href="{url}">{title}</a> — {company}, {City} ({sim:.0%})`, then `…and N more` if needed.
  - `TelegramClient(token: str, chat_id: str, dry_run: bool, http: httpx.Client | None = None)`
    - `.send(html: str, reply_markup: dict | None = None) -> None`: `POST https://api.telegram.org/bot{token}/sendMessage` with `parse_mode=HTML` and `disable_web_page_preview=true`. It raises on a non-2xx response. With `dry_run`, it only logs.
    - `.answer_callback(callback_id: str, text: str) -> None`
  - `metrics.emit(name: str, value: float, unit: str = "Seconds") -> None`: prints a CloudWatch EMF JSON line, namespace `JobAgents`, dimension `env`.
  - `handlers.alerter.handler(event, context) -> {"batchItemFailures": [...]}`. For each record:
    1. Parse the `Job`, run `decide`, and skip `drop`.
    2. If `claim_alert` returns False, skip (duplicate).
    3. `instant` → `send` + `emit("PipelineDelaySeconds", now - first_seen_at)`. When `posted_at` is set and `job.source != "workday"` (Workday dates are day-level only), also `emit("DetectionDelaySeconds", first_seen_at - posted_at)`.
    4. `digest` → `add_digest`.
    5. If sending raises: `release_alert`, then add the record's `messageId` to the failures.

- [ ] **Step 1: Write the failing tests**

```python
def test_alert_escapes_html(make_job):
    html, _ = format_job_alert(make_job(title="R&D <Platform> Eng"), DEC, NOW)
    assert "R&amp;D &lt;Platform&gt; Eng" in html
def test_callback_data_within_64_bytes(make_job):
    _, kb = format_job_alert(make_job(company_id="x" * 50, external_id="/job/" + "y" * 200), DEC, NOW)
    assert all(len(b["callback_data"].encode()) <= 64 for row in kb["inline_keyboard"] for b in row if "callback_data" in b)
def test_dry_run_makes_no_http_call(): ...
@mock_aws
def test_duplicate_record_alerts_once(...):     # same job in 2 records → exactly 1 sendMessage call (respx)
@mock_aws
def test_send_failure_releases_claim_and_reports_failure(...):  # Telegram 500 → batchItemFailures == [{"itemIdentifier": id}], claim_alert works again
@mock_aws
def test_digest_level_job_is_stored_not_sent(...):
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement `formatting.py`, `telegram.py`, `metrics.py`, and the alerter handler** (filter, store and client are built once per warm container).
- [ ] **Step 4: Run them; they pass.**
- [ ] **Step 5: Commit** — `git commit -m "feat: Telegram alerts with idempotency and delay metrics"`

---

### Task 13: Digest handler + Telegram webhook handler

**Files:**
- Create: `src/jobagents/handlers/digest.py`, `src/jobagents/handlers/telegram_webhook.py`
- Test: `tests/integration/handlers/test_digest.py`, `tests/integration/handlers/test_telegram_webhook.py`

**Interfaces:**
- Consumes: `AlertStore`, `TelegramClient`, `format_digest`, `aws.get_param`, `Settings`
- Produces:
  - `handlers.digest.handler(event, context) -> {"sent": int}`: `pop_digest()`; if it's empty, return `{"sent": 0}`; otherwise send one `format_digest` message.
  - `handlers.telegram_webhook.handler(event, context) -> {"statusCode": int, "body": str}`. This is a Lambda Function URL event; the body is base64-decoded when `isBase64Encoded`.
    - Return 403 if the `x-telegram-bot-api-secret-token` header (case-insensitive) doesn't equal the SSM secret, or if `callback_query.message.chat.id` isn't the configured chat id.
    - `skip:{hash}` → `record_skip` + answer "Skipped"
    - `watch:{company_id}` → `add_watch` + answer "Watching {company_id}"
    - Anything else → answer "Unknown action"
    - Always return 200 after a valid request.

- [ ] **Step 1: Write the failing tests**

```python
def test_digest_empty_sends_nothing(...): ...       # {"sent": 0}, no HTTP call
def test_digest_sends_one_message(...): ...         # 3 items → 1 sendMessage, store empty after
def test_webhook_rejects_bad_secret(...): ...       # 403
def test_webhook_rejects_other_chat(...): ...       # 403
def test_webhook_watch_adds_override(...): ...      # 200, watch_overrides() == {"acme"}
def test_webhook_skip_records_skip(...): ...
```

- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement both handlers.**
- [ ] **Step 4: Run them; they pass** — and run the full suite: `uv run pytest -v`, all green.
- [ ] **Step 5: Commit** — `git commit -m "feat: digest and Telegram webhook handlers"`

---

### Task 14: Container image

**Files:**
- Create: `Dockerfile` (`.dockerignore` already exists from setup)

**Interfaces:**
- Produces:
  - One arm64 image; each Lambda picks its handler with `image_config.command`.
  - Handler strings: `jobagents.handlers.dispatcher.handler`, `jobagents.handlers.scanner.handler`, `jobagents.handlers.alerter.handler`, `jobagents.handlers.digest.handler`, `jobagents.handlers.telegram_webhook.handler`.
  - The embedding model is baked in at `/opt/models` (`JA_MODEL_DIR`).

- [ ] **Step 1: Write the `Dockerfile`**
  - Base: `public.ecr.aws/lambda/python:3.12-arm64`.
  - Install the locked runtime deps: `uv export --frozen --no-dev --no-hashes -o requirements.txt`, then `pip install -r requirements.txt -t ${LAMBDA_TASK_ROOT}`.
  - Copy `src/jobagents`.
  - Pre-download the model: `python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/models')"`.
  - Set `ENV JA_MODEL_DIR=/opt/models`.
  - `.dockerignore`: `.venv`, `tests`, `infra`, `config/local`, `.git`.
- [ ] **Step 2: Build it** — `docker build --platform linux/arm64 -t jobagents:dev .` → exit 0.
- [ ] **Step 3: Check the imports and the model inside the image** — `docker run --rm --platform linux/arm64 --entrypoint python jobagents:dev -c "import jobagents.handlers.alerter, os; print(os.listdir('/opt/models'))"` → prints a non-empty list.
- [ ] **Step 4: Commit** — `git commit -m "build: Lambda arm64 container image with baked embedding model"`

---

### Task 15: Terraform bootstrap (state, ECR, GitHub OIDC role)

**Files:**
- Create: `infra/bootstrap/main.tf`, `variables.tf`, `outputs.tf`

**Interfaces:**
- Produces outputs:
  - `state_bucket`
  - `ecr_repository_url`
  - `deploy_role_arn`
- Inputs:
  - `github_repo` (`owner/name`)
  - `region` (default `ap-south-1`)
- Resources:
  - **State bucket:** an S3 bucket with versioning, SSE-S3 encryption and public access blocked.
  - **ECR repository `jobagents`:** with a lifecycle rule that keeps the last 10 images.
  - **GitHub OIDC provider:** for `token.actions.githubusercontent.com`.
  - **IAM role `jobagents-deploy`:**
    - Trusted only for `repo:{github_repo}:ref:refs/heads/main` and `repo:{github_repo}:environment:*`.
    - Its policy allows only these services: lambda, sqs, dynamodb, scheduler, ecr, s3, logs, cloudwatch, sns, budgets, `ssm:GetParameter`.
    - Resources must be named `jobagents-*`.
    - It also allows `iam:*Role*`/`iam:PassRole` on `arn:aws:iam::*:role/jobagents-*`.
- Local state, applied once by hand (Task 18).

- [ ] **Step 1: Write the module.**
- [ ] **Step 2: Validate** — `terraform -chdir=infra/bootstrap init -backend=false` then `terraform -chdir=infra/bootstrap validate` → "Success! The configuration is valid." Also `terraform fmt -check -recursive infra` → exit 0.
- [ ] **Step 3: Commit** — `git commit -m "infra: bootstrap state bucket, ECR, GitHub OIDC deploy role"`

---

### Task 16: Terraform app stack

**Files:**
- Create: the module `infra/modules/app/` (`variables.tf`, `dynamodb.tf`, `sqs.tf`, `s3.tf`, `lambda.tf`, `scheduler.tf`, `iam.tf`, `alarms.tf`, `budgets.tf`, `outputs.tf`, `versions.tf`), and two root modules `infra/envs/staging/` and `infra/envs/prod/`, each with `backend.tf`, `providers.tf`, `main.tf` (calls `../../modules/app`), `variables.tf`, `outputs.tf` and `terraform.tfvars`

**Interfaces:**
- Consumes: Task 14 handler strings; Task 15 outputs
- Produces:
  - Variables:
    - `env` (`staging` | `prod`)
    - `image_uri`
    - `schedules_enabled` (bool)
    - `dry_run` (bool)
    - `telegram_token_param`, `telegram_chat_id_param`, `telegram_secret_param`
    - `alert_email`
  - Outputs:
    - `webhook_url`
    - `config_bucket`
    - `state_table`
    - `scanner_function_name`
  - Every resource is named `jobagents-${var.env}-*`.
- Resources:
  - **Backend** (in each env): `backend "s3" { key = "jobagents/<env>.tfstate", region = "ap-south-1", use_lockfile = true }`. The bucket comes from `-backend-config="bucket=..."`.
  - **Per-env values** live in `terraform.tfvars`: staging `env = "staging"`, `schedules_enabled = false`, `dry_run = true`; prod `env = "prod"`, `schedules_enabled = true`, `dry_run = false`. Only `image_uri` and `alert_email` are passed at apply time.
  - **DynamoDB** `state` table:
    - keys `pk`/`sk` (S)
    - PROVISIONED: prod 10/10, staging 2/2
    - TTL on `expires_at`
    - point-in-time recovery off
  - **SQS:** `scan` and `newjobs`, each with a DLQ (`maxReceiveCount = 3`); visibility timeout = 6 × the consumer's timeout.
  - **S3:** a private, encrypted `config` bucket.
    - **Staging only** (`count`/`for_each` on `env == "staging"`): upload every file under `config/examples/` to `config/` in the bucket, keeping relative paths (`aws_s3_object` with `for_each = fileset(...)`). Staging then never needs personal data, and the smoke test has a real company to scan.
    - **Prod** gets your private config synced by hand (Task 18).
  - **Lambdas** (`package_type = "Image"`, `architectures = ["arm64"]`, no `vpc_config`, log group retention 7):

    | Lambda | Memory | Timeout |
    |---|---|---|
    | dispatcher | 256 MB | 30 s |
    | scanner | 256 MB | 60 s |
    | alerter | 1024 MB | 60 s |
    | digest | 256 MB | 30 s |
    | webhook | 256 MB | 10 s |

    Env: `JA_*` from the variables, plus the queue URLs, table name and `JA_CONFIG_URI=s3://{bucket}/config`.
  - **Event source mappings:**
    - scan → scanner: `batch_size = 1`, `scaling_config.maximum_concurrency = 5`
    - newjobs → alerter: `batch_size = 10`, `maximum_concurrency = 2`
    - both: `function_response_types = ["ReportBatchItemFailures"]`
  - **Webhook Function URL:** `authorization_type = "NONE"`; the secret is checked in code.
  - **EventBridge Scheduler** (state ENABLED/DISABLED from `schedules_enabled`):
    - `rate(3 minutes)` → dispatcher `{"tier":"watchlist"}`
    - `rate(30 minutes)` → dispatcher `{"tier":"normal"}`
    - `cron(30 7 * * ? *)` and `cron(0 19 * * ? *)` → digest, with `schedule_expression_timezone = "Asia/Kolkata"`
  - **IAM:** one role per function, least privilege: only its queues, the table, the config bucket (read), and its SSM params.
  - **Alarms:** each DLQ alarms when `ApproximateNumberOfMessagesVisible > 0`, to an SNS topic with an email subscription to `alert_email`.
  - **Budgets** (prod only, `count = var.env == "prod" ? 1 : 0`): monthly cost budgets of $5 and $10 with email notifications.

- [ ] **Step 1: Write the module.**
- [ ] **Step 2: Validate** — for `infra/envs/staging` and `infra/envs/prod`: `terraform -chdir=<dir> init -backend=false` then `terraform -chdir=<dir> validate` → "Success!" Also `terraform fmt -check -recursive infra` → exit 0.
- [ ] **Step 3: Static check that the cost traps are absent** — `Get-ChildItem infra -Recurse -Filter *.tf | Select-String -Pattern "aws_nat_gateway|aws_lb|aws_eks|aws_db_instance|aws_eip|aws_secretsmanager|vpc_config"` → no matches.
- [ ] **Step 4: Commit** — `git commit -m "infra: serverless app stack (Lambda, SQS, DynamoDB, Scheduler, alarms, budgets)"`

---

### Task 17: Deploy pipeline + Telegram webhook registration

**Files:**
- Create: `.github/workflows/deploy.yml`, `scripts/set_telegram_webhook.py`, `tests/smoke/scan_event.json`
- Modify: `.github/workflows/ci.yml` (add `terraform fmt -check`, `terraform validate` for `infra/bootstrap` and both envs, and `uvx --from actionlint-py actionlint`)
- Test: `tests/unit/integrations/test_set_webhook.py`

**Interfaces:**
- Consumes:
  - Task 15 outputs, stored as GitHub repo variables `AWS_DEPLOY_ROLE_ARN`, `TF_STATE_BUCKET`, `ECR_REPOSITORY_URL`
  - GitHub environment `prod` with the user as required reviewer
- Produces:
  - `set_webhook(token: str, url: str, secret: str, http: httpx.Client | None = None) -> None` in `integrations/telegram.py`: calls `setWebhook` with `secret_token` and `allowed_updates=["callback_query"]`.
  - CLI: `uv run python scripts/set_telegram_webhook.py --url URL --env prod`. It reads the token and secret from SSM.

- [ ] **Step 1: Write the failing test** — `test_set_webhook_sends_secret_and_allowed_updates` (respx asserts the JSON body contains `secret_token` and `allowed_updates == ["callback_query"]`).
- [ ] **Step 2: Run to verify it fails; implement; run to verify it passes.**
- [ ] **Step 3: Write `deploy.yml`** (on push to `main`):
  1. **build:** runs on `ubuntu-24.04-arm`, `permissions: id-token: write`. Uses `aws-actions/configure-aws-credentials@v4` (role from vars), then `aws-actions/amazon-ecr-login@v2`, then `docker/build-push-action` tagged `${{ github.sha }}`. Output: the image digest URI.
  2. **staging:** `terraform -chdir=infra/envs/staging init -backend-config="bucket=${{ vars.TF_STATE_BUCKET }}"`, then `terraform -chdir=infra/envs/staging apply -auto-approve -var image_uri=<digest>`.
  3. **smoke:** `aws lambda invoke --function-name jobagents-staging-scanner --payload fileb://tests/smoke/scan_event.json out.json`. `scan_event.json` is an SQS-shaped event whose body is `{"company_ids": ["<id of the greenhouse row in config/examples/companies.csv>"], "tier": "watchlist"}`. The step fails if `FunctionError` is set or `out.json` has a non-empty `batchItemFailures`.
  4. **prod** (`environment: prod`, so it needs approval): the same two commands in `infra/envs/prod`.
- [ ] **Step 4: Lint the workflows** — `uvx --from actionlint-py actionlint` → exit 0.
- [ ] **Step 5: Commit** — `git commit -m "ci: deploy pipeline with staging smoke test and gated prod"`

---

### Task 18: Go live and verify end to end

**Files:**
- Create: `docs/runbooks/phase-1-go-live.md` (the steps below, written for the user), `scripts/forget_job.py` (CLI: `--env prod --company <id> --job-id <external_id>`, which calls `SnapshotStore.forget`)

**Interfaces:**
- Consumes: everything above.

Steps marked *(you)* need the user's own accounts and clicks.

- [ ] **Step 1 *(you)*: Accounts and guardrails**
  - Create and secure the AWS account (`docs/guides/aws-account.md`).
  - In Service Quotas, request a Lambda concurrent-executions increase to 1000 (the normal default).
  - Create the `prod` GitHub environment with yourself as reviewer (`docs/guides/github-repo.md`).
  - Create the Telegram bot and get your chat id (`docs/guides/telegram-bot.md`).
- [ ] **Step 2: Bootstrap** — `terraform -chdir=infra/bootstrap apply -var github_repo=<owner/name>`. Then set the three GitHub repo variables from its outputs.
- [ ] **Step 3 *(you)*: Secrets** — create the SSM SecureString params `/jobagents/telegram/token`, `/jobagents/telegram/chat_id` and `/jobagents/telegram/webhook_secret` (a random 32+ char string; Telegram allows `A-Za-z0-9_-`).
- [ ] **Step 4: Private config**
  1. In `config/local/`, write `profile.yaml`, `resumes/*.txt`, and `companies_input.csv` (≥ 20 watchlist + ≥ 100 normal companies).
  2. Run `uv run python scripts/build_companies.py config/local/companies_input.csv config/local/companies.csv`.
  3. Review the "unsupported" list.
- [ ] **Step 5: Deploy prod**
  1. Push to `main` and approve the `prod` job in GitHub Actions. The dispatcher idles with `config missing` until the next step.
  2. Sync your config: `aws s3 sync config/local/ s3://<prod config_bucket>/config/ --exclude companies_input.csv`.
  3. Register the webhook: `uv run python scripts/set_telegram_webhook.py --url <webhook_url> --env prod`.
- [ ] **Step 6: Verify the baseline is silent** — the first ~30 minutes of scans send **no** Telegram messages. In CloudWatch Logs for the scanner, lines show `"new": 0` and only rare `errors`.
- [ ] **Step 7: Verify an instant alert end to end**
  1. Pick a currently open job at a watchlist company that matches your profile.
  2. Run `uv run python scripts/forget_job.py --env prod --company <id> --job-id <external_id>`.
  3. Expected: the Telegram alert arrives within ≤ 3 minutes (one watchlist cycle), and the buttons work. **Skip** answers "Skipped"; **Watch company** answers "Watching <id>".
- [ ] **Step 8: Verify the numbers after 48 h** — in CloudWatch metrics `JobAgents`:
  - `DetectionDelaySeconds` p95 ≤ 300 for watchlist alerts
  - `PipelineDelaySeconds` p95 ≤ 60
  - AWS Billing shows $0.00 in Lambda/SQS/DynamoDB usage charges
  - DLQs are empty
- [ ] **Step 9: Commit the runbook and tag** — `git commit -m "docs: phase 1 runbook"` then `git tag phase-1`.
