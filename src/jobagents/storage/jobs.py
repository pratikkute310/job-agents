"""Jobs in Postgres."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jobagents.storage.tables import JobRow


class JobStore:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def count_by_status(self) -> dict[str, int]:
        """How many jobs are in each status; statuses with no jobs are left out."""
        query = select(JobRow.status, func.count()).group_by(JobRow.status)
        async with self._sessions() as session:
            rows = (await session.execute(query)).all()
        return {status: count for status, count in rows}
