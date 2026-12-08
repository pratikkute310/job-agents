# Contributing

This is a personal project, but it's run like a team codebase.

## Workflow

1. Branch from `main`: `feat/…`, `fix/…`, `ci/…`, `docs/…`, `chore/…`.
2. Work test-first: a failing test, the code that passes it, a commit.
3. Start Postgres (`docker compose up -d db`) and run `uv run poe check` (lint, format, types, architecture layers, tests).
4. Open a pull request using the template; CI must pass before merging.

## Commits

[Conventional Commits](https://www.conventionalcommits.org): `feat: …`, `fix: …`, `ci: …`, `docs: …`, `chore: …`, `test: …`, `build: …`.

## Code rules

- Respect the layers in [docs/architecture/project-structure.md](docs/architecture/project-structure.md); `lint-imports` fails the build otherwise.
- `app/` and `bot/` stay thin: parse the input, call a service, format the reply.
- All I/O goes through `integrations/` or `storage/`, so `domain/` stays pure.
- Schema changes go through a new Alembic migration, never by editing an old one.
- Strict typing (`mypy --strict`); Pydantic models at every boundary.
- No personal data, secrets or real resumes in git: they live in `config/local/` and `.env` (both git-ignored).

## Architecture decisions

A decision that is hard to reverse (a new service, datastore or framework) gets an ADR in [docs/architecture/adr/](docs/architecture/adr/).
