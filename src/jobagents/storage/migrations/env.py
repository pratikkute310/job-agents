"""Alembic environment: runs migrations on a sync engine for the URL `upgrade_database` passes."""

from alembic import context
from sqlalchemy import create_engine, pool

from jobagents.storage.tables import Base

url = context.config.attributes.get("url") or context.config.get_main_option("sqlalchemy.url")
if not url:
    raise RuntimeError("No database URL: call jobagents.storage.db.upgrade_database(url)")

engine = create_engine(url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
