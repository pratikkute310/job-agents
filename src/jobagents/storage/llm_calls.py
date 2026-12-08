"""The Claude cost log: one row per call, summed for the monthly cap."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jobagents.domain.llm import LlmCall
from jobagents.storage.tables import LlmCallRow


class LlmCallStore:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def record(self, call: LlmCall) -> None:
        row = LlmCallRow(
            task=call.task,
            model=call.usage.model,
            input_tokens=call.usage.input_tokens,
            output_tokens=call.usage.output_tokens,
            cache_read_tokens=call.usage.cache_read_tokens,
            cache_write_tokens=call.usage.cache_write_tokens,
            cost_usd=Decimal(str(call.cost_usd)),
            created_at=call.at,
        )
        async with self._sessions() as session:
            session.add(row)
            await session.commit()

    async def spent_since(self, start: datetime) -> float:
        """Dollars spent on calls made at or after `start`."""
        query = select(func.coalesce(func.sum(LlmCallRow.cost_usd), 0)).where(
            LlmCallRow.created_at >= start
        )
        async with self._sessions() as session:
            total = (await session.execute(query)).scalar_one()
        return float(total)
