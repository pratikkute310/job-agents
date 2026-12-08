# Tests

```
tests/
├── conftest.py      shared fixtures (make_job, company_factory, profile, load_fixture, Postgres sessions)
├── unit/            one module at a time; mirrors src/jobagents/ (unit/domain, unit/integrations/ats, ...)
│                    HTTP is faked with respx, so nothing leaves the machine
├── integration/     code that needs real Postgres (docker compose up -d db): stores, graphs
├── fixtures/        recorded API responses from real job boards (greenhouse_jobs.json, ...)
```

| Command | Runs |
|---|---|
| `uv run pytest` | unit + integration, skips `@pytest.mark.slow` |
| `uv run pytest tests/unit` | unit only |
| `uv run pytest -m slow` | tests that download the embedding model or hit the network |

Rules: write the failing test first; a bug fix starts with a test that reproduces it; never call real external services from `unit/` or `integration/`.
