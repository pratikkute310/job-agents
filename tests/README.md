# Tests

```
tests/
├── conftest.py      shared fixtures (make_job, company_factory, profile, state_table, load_fixture)
├── unit/            one module at a time; mirrors src/jobagents/ (unit/domain, unit/ingestion/connectors, ...)
│                    HTTP is faked with respx and AWS with moto, so nothing leaves the machine
├── integration/     Lambda handlers wired end to end inside the process (moto + respx)
│   └── handlers/
├── fixtures/        recorded API responses from real job boards (greenhouse_jobs.json, ...)
└── smoke/           events sent to the deployed staging stack by the deploy pipeline
```

| Command | Runs |
|---|---|
| `uv run pytest` | unit + integration, skips `@pytest.mark.slow` |
| `uv run pytest tests/unit` | unit only |
| `uv run pytest -m slow` | tests that download the embedding model or hit the network |

Rules: write the failing test first; a bug fix starts with a test that reproduces it; never call real external services from `unit/` or `integration/`.
