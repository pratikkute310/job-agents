"""Builds the app's long-lived pieces once, and the services the bot calls."""

from dataclasses import dataclass
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import yaml
from anthropic import AsyncAnthropic
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from jobagents.bot.formatting import format_status
from jobagents.core.settings import Settings
from jobagents.domain.models import Company
from jobagents.domain.profile import Profile
from jobagents.domain.search import SavedSearch
from jobagents.graphs.search import SearchDeps, SearchOutcome, run_search
from jobagents.integrations.ats import make_client
from jobagents.integrations.freehire import FreehireClient
from jobagents.integrations.telegram import TelegramClient
from jobagents.llm.client import AnthropicLlm, month_start
from jobagents.ml.embeddings import FastEmbedder
from jobagents.search.prefilter import Prefilter
from jobagents.search.scoring import Scorer
from jobagents.storage.config import load_companies, load_profile, load_resumes
from jobagents.storage.db import make_engine, make_sessions
from jobagents.storage.jobs import JobStore
from jobagents.storage.llm_calls import LlmCallStore
from jobagents.storage.searches import SearchStore

EXAMPLES = "config/examples"


class ConfigError(Exception):
    """The personal config is missing or incomplete; the message says what to fix."""


def load_config(config_dir: Path) -> tuple[Profile, list[Company], dict[str, str]]:
    """The profile, the watched companies (optional) and the resume texts."""
    if not (config_dir / "profile.yaml").exists():
        raise ConfigError(
            f"Missing {(config_dir / 'profile.yaml').as_posix()}: copy {EXAMPLES}/profile.yaml "
            "there and fill it in (docs/guides/local-setup.md)"
        )
    try:
        profile = load_profile(config_dir)
    except (ValidationError, yaml.YAMLError) as error:
        raise ConfigError(f"profile.yaml isn't valid: {_problems(error)}") from None
    if not profile.resumes:
        raise ConfigError(
            f"profile.yaml lists no resumes: add a `resumes:` section (see {EXAMPLES}/profile.yaml)"
        )
    missing = [path for path in profile.resumes.values() if not (config_dir / path).exists()]
    if missing:
        raise ConfigError(f"Resume file not found in {config_dir.as_posix()}: {', '.join(missing)}")
    companies: list[Company] = []
    if (config_dir / "companies.csv").exists():
        try:
            companies = load_companies(config_dir)
        except ValidationError as error:
            raise ConfigError(f"companies.csv isn't valid: {_problems(error)}") from None
    return profile, companies, load_resumes(config_dir, profile)


def _problems(error: ValidationError | yaml.YAMLError) -> str:
    """A short, one-line summary: which fields are wrong and why."""
    if isinstance(error, ValidationError):
        return "; ".join(
            f"{'.'.join(map(str, item['loc'])) or 'file'}: {item['msg']}" for item in error.errors()
        )
    return str(error).splitlines()[0]


class AppServices:
    """What the bot and the scheduler can ask for (the BotServices protocol)."""

    def __init__(self, deps: SearchDeps, llm_calls: LlmCallStore) -> None:
        self._deps = deps
        self._llm_calls = llm_calls

    async def status_text(self) -> str:
        profile = self._deps.profile
        try:
            counts = await self._deps.jobs.count_by_status()
            start = month_start(self._deps.clock(), ZoneInfo(profile.timezone))
            spent = await self._llm_calls.spent_since(start)
            saved = len(await self._deps.searches.list_saved())
        except SQLAlchemyError:
            return "⚠️ Running · database unreachable: docker compose up -d db"
        return format_status(counts, spent, profile.llm_monthly_budget_usd, saved)

    async def find(self, prompt: str) -> SearchOutcome:
        return await run_search(self._deps, prompt=prompt)

    async def run_saved(self, saved: SavedSearch) -> SearchOutcome:
        return await run_search(self._deps, saved=saved)

    async def save_latest(self) -> SavedSearch | None:
        return await self._deps.searches.save_latest()

    async def list_saved(self) -> list[SavedSearch]:
        return await self._deps.searches.list_saved()

    async def unsave(self, search_id: int) -> bool:
        return await self._deps.searches.unsave(search_id)

    def saved_search_times(self) -> list[time]:
        return self._deps.profile.saved_search_times


@dataclass
class AppContext:
    settings: Settings
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    telegram: TelegramClient
    http: httpx.AsyncClient
    anthropic: Any  # anthropic.AsyncAnthropic
    services: AppServices
    profile: Profile


async def build_app(settings: Settings) -> AppContext:
    """Raises ConfigError when the personal config isn't usable yet."""
    profile, companies, resumes = load_config(settings.config_dir)
    engine = make_engine(settings.database_url)
    sessions = make_sessions(engine)
    telegram = TelegramClient(
        settings.telegram_bot_token.get_secret_value(), settings.telegram_chat_id
    )
    http = make_client()
    llm_calls = LlmCallStore(sessions)
    # Credentials come from ANTHROPIC_API_KEY or `ant auth login`; checked on the first call.
    anthropic = AsyncAnthropic()

    def clock() -> datetime:
        return datetime.now(UTC)

    llm = AnthropicLlm(
        anthropic, llm_calls, profile.llm_monthly_budget_usd, profile.timezone, clock
    )
    deps = SearchDeps(
        llm=llm,
        freehire=FreehireClient(http),
        http=http,
        jobs=JobStore(sessions),
        searches=SearchStore(sessions),
        prefilter=Prefilter(profile, resumes, FastEmbedder(str(settings.model_dir))),
        scorer=Scorer(llm, resumes),
        profile=profile,
        companies=companies,
        clock=clock,
    )
    services = AppServices(deps, llm_calls)
    return AppContext(settings, engine, sessions, telegram, http, anthropic, services, profile)


async def close_app(ctx: AppContext) -> None:
    await ctx.telegram.aclose()
    await ctx.http.aclose()
    await ctx.anthropic.close()
    await ctx.engine.dispose()
