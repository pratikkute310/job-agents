"""Searches in Postgres: every /find is recorded; /save marks the latest one to rerun."""

from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jobagents.domain.search import SavedSearch, SearchFilters
from jobagents.storage.tables import SearchRow


class SearchStore:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def add(self, prompt: str, filters: SearchFilters, now: datetime) -> int:
        row = SearchRow(prompt=prompt, filters=filters.model_dump(), saved=False, created_at=now)
        async with self._sessions() as session:
            session.add(row)
            await session.commit()
            return row.id

    async def save_latest(self) -> SavedSearch | None:
        """Mark the most recent search as saved and return it; None if there's none."""
        async with self._sessions() as session:
            query = select(SearchRow).order_by(SearchRow.id.desc()).limit(1)
            row = (await session.execute(query)).scalar_one_or_none()
            if row is None:
                return None
            row.saved = True
            await session.commit()
            return _saved(row)

    async def list_saved(self) -> list[SavedSearch]:
        query = select(SearchRow).where(SearchRow.saved).order_by(SearchRow.id)
        async with self._sessions() as session:
            return [_saved(row) for row in (await session.execute(query)).scalars()]

    async def unsave(self, search_id: int) -> bool:
        """Stop running a saved search; False if it wasn't saved."""
        query = (
            update(SearchRow)
            .where(SearchRow.id == search_id, SearchRow.saved)
            .values(saved=False)
            .returning(SearchRow.id)
        )
        async with self._sessions() as session:
            changed = (await session.execute(query)).scalar_one_or_none()
            await session.commit()
        return changed is not None

    async def get(self, search_id: int) -> SavedSearch | None:
        async with self._sessions() as session:
            row = await session.get(SearchRow, search_id)
            return _saved(row) if row is not None else None


def _saved(row: SearchRow) -> SavedSearch:
    return SavedSearch(
        id=row.id,
        prompt=row.prompt,
        filters=SearchFilters.model_validate(row.filters),
        created_at=row.created_at,
    )
