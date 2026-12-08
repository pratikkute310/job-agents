import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from jobagents.storage.tables import JobRow


async def test_migrations_create_the_tables_and_pgvector(sessions):
    async with sessions() as s:
        names = set(
            (
                await s.execute(text("select tablename from pg_tables where schemaname='public'"))
            ).scalars()
        )
        ext = (await s.execute(text("select extname from pg_extension"))).scalars().all()
    assert {"searches", "jobs", "scores", "llm_calls", "alembic_version"} <= names
    assert "vector" in ext


async def test_job_dedupe_key_is_unique(sessions, job_row_fields):
    async with sessions() as s:
        s.add_all(
            [JobRow(**job_row_fields(external_id="1")), JobRow(**job_row_fields(external_id="2"))]
        )
        with pytest.raises(IntegrityError):
            await s.commit()
