# Contributing

This is a personal project, but it's run like a team codebase.

## Workflow

1. Branch from `main`: `feat/…`, `fix/…`, `infra/…`, `ci/…`, `docs/…`, `chore/…`.
2. Work test-first: a failing test, the code that passes it, a commit.
3. Run `uv run poe check` (lint, format, types, architecture layers, tests).
4. Open a pull request using the template; CI must pass before merging.
5. Merging to `main` deploys to staging, then to prod after approval.

## Commits

[Conventional Commits](https://www.conventionalcommits.org): `feat: …`, `fix: …`, `infra: …`, `ci: …`, `docs: …`, `chore: …`, `test: …`, `build: …`.

## Code rules

- Respect the layers in [docs/architecture/project-structure.md](docs/architecture/project-structure.md); `lint-imports` fails the build otherwise.
- `src/jobagents/handlers/` stays thin: parse the event, wire dependencies, call a service.
- All I/O goes through `integrations/` or `storage/`, so `domain/` stays pure.
- Strict typing (`mypy --strict`); Pydantic models at every boundary.
- No personal data, secrets or real resumes in git: they live in `config/local/` (git-ignored), S3 and SSM.

## Architecture decisions

A decision that is hard to reverse (a new service, datastore or framework) gets an ADR in [docs/architecture/adr/](docs/architecture/adr/).
