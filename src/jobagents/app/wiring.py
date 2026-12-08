"""Builds the app's long-lived pieces once, and the services the bot calls."""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from jobagents.core.settings import Settings
from jobagents.integrations.telegram import TelegramClient
from jobagents.storage.db import make_engine, make_sessions
from jobagents.storage.jobs import JobStore


@dataclass
class AppContext:
    settings: Settings
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    telegram: TelegramClient
    jobs: JobStore


async def build_app(settings: Settings) -> AppContext:
    engine = make_engine(settings.database_url)
    sessions = make_sessions(engine)
    telegram = TelegramClient(
        settings.telegram_bot_token.get_secret_value(), settings.telegram_chat_id
    )
    return AppContext(settings, engine, sessions, telegram, JobStore(sessions))


async def close_app(ctx: AppContext) -> None:
    await ctx.telegram.aclose()
    await ctx.engine.dispose()


class JobCounts(Protocol):
    async def count_by_status(self) -> dict[str, int]: ...


class AppServices:
    """What the bot can ask for (the BotServices protocol)."""

    def __init__(self, jobs: JobCounts) -> None:
        self._jobs = jobs

    async def status_text(self) -> str:
        try:
            counts = await self._jobs.count_by_status()
        except SQLAlchemyError:
            return "⚠️ Running · database unreachable: docker compose up -d db"
        return f"✅ Running · database ok · jobs stored: {sum(counts.values())}"
