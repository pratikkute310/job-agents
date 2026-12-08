"""Calls Claude for structured output, logs every call's cost, and stops at the monthly cap."""

from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from jobagents.domain.llm import LlmCall, LlmUsage
from jobagents.llm.models import cost_usd
from jobagents.storage.llm_calls import LlmCallStore

Effort = Literal["low", "medium", "high"]


class LlmError(Exception):
    """A Claude call didn't produce a usable answer."""


class BudgetExceeded(LlmError):
    """This month's Claude spend has reached the cap; no call was made."""


class LlmRefused(LlmError):
    """Claude declined to answer."""


class Llm(Protocol):
    async def parse[T: BaseModel](
        self,
        *,
        task: str,
        model: str,
        system: str,
        user: str,
        output: type[T],
        effort: Effort = "low",
        max_tokens: int = 4000,
    ) -> T: ...


class AnthropicLlm:
    """`client` is an `anthropic.AsyncAnthropic`. The system prompt is marked for caching,
    so repeated calls with the same instructions cost less."""

    def __init__(
        self,
        client: Any,
        calls: LlmCallStore,
        monthly_budget_usd: float,
        timezone: str,
        clock: Callable[[], datetime],
    ) -> None:
        self._client = client
        self._calls = calls
        self._budget = monthly_budget_usd
        self._tz = ZoneInfo(timezone)
        self._clock = clock

    async def parse[T: BaseModel](
        self,
        *,
        task: str,
        model: str,
        system: str,
        user: str,
        output: type[T],
        effort: Effort = "low",
        max_tokens: int = 4000,
    ) -> T:
        now = self._clock()
        spent = await self._calls.spent_since(month_start(now, self._tz))
        if spent >= self._budget:
            raise BudgetExceeded(
                f"Claude spend this month is ${spent:.2f}, at the ${self._budget:.2f} cap"
            )
        response = await self._client.messages.parse(
            model=model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
            output_format=output,
            output_config={"effort": effort},
        )
        usage = _usage(model, response.usage)
        await self._calls.record(LlmCall(task=task, usage=usage, cost_usd=cost_usd(usage), at=now))
        if response.stop_reason == "refusal":
            raise LlmRefused(f"{task}: Claude declined to answer")
        parsed = response.parsed_output
        if not isinstance(parsed, output):
            raise LlmError(f"{task}: no structured answer (stop reason {response.stop_reason})")
        return parsed


def month_start(now: datetime, tz: ZoneInfo) -> datetime:
    """Midnight on the 1st of `now`'s month, in `tz`: the monthly budget resets then."""
    return now.astimezone(tz).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _usage(model: str, usage: Any) -> LlmUsage:
    return LlmUsage(
        model=model,
        input_tokens=getattr(usage, "input_tokens", None) or 0,
        output_tokens=getattr(usage, "output_tokens", None) or 0,
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", None) or 0,
        cache_write_tokens=getattr(usage, "cache_creation_input_tokens", None) or 0,
    )
