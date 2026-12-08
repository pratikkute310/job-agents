from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from pydantic import BaseModel

from jobagents.domain.llm import LlmCall, LlmUsage
from jobagents.llm.client import AnthropicLlm, BudgetExceeded, LlmError, LlmRefused
from jobagents.llm.models import HAIKU, SONNET, cost_usd
from jobagents.storage.llm_calls import LlmCallStore

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=IST)


class Answer(BaseModel):
    text: str


def response(parsed=None, stop_reason="end_turn", cache_read=0):
    usage = SimpleNamespace(
        input_tokens=1000,
        output_tokens=200,
        cache_read_input_tokens=cache_read,
        cache_creation_input_tokens=None,
    )
    return SimpleNamespace(parsed_output=parsed, stop_reason=stop_reason, usage=usage)


def make_llm(sessions, reply, now=NOW, budget=20.0):
    parse = AsyncMock(return_value=reply)
    sdk = SimpleNamespace(messages=SimpleNamespace(parse=parse))
    llm = AnthropicLlm(sdk, LlmCallStore(sessions), budget, "Asia/Kolkata", lambda: now)
    return llm, parse


def test_haiku_cost():
    usage = LlmUsage(model=HAIKU, input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost_usd(usage) == pytest.approx(0.60)


def test_sonnet_cost_counts_cache_tokens():
    usage = LlmUsage(
        model=SONNET,
        input_tokens=1_000_000,
        output_tokens=0,
        cache_read_tokens=1_000_000,
        cache_write_tokens=1_000_000,
    )
    assert cost_usd(usage) == pytest.approx(2.00 + 0.10 + 2.50)


def test_unknown_model_cost_is_refused():
    with pytest.raises(KeyError):
        cost_usd(LlmUsage(model="claude-unknown", input_tokens=1, output_tokens=1))


async def test_parse_records_cost_and_caches_the_system_prompt(sessions):
    llm, parse = make_llm(sessions, response(Answer(text="hi")))
    result = await llm.parse(
        task="score", model=HAIKU, system="You score jobs.", user="Job: x", output=Answer
    )
    assert result == Answer(text="hi")
    kwargs = parse.await_args.kwargs
    assert kwargs["system"][0] == {
        "type": "text",
        "text": "You score jobs.",
        "cache_control": {"type": "ephemeral"},
    }
    assert kwargs["messages"] == [{"role": "user", "content": "Job: x"}]
    assert kwargs["output_format"] is Answer and kwargs["output_config"] == {"effort": "low"}
    assert (kwargs["model"], kwargs["max_tokens"]) == (HAIKU, 4000)
    # 1000 in at $0.10/M + 200 out at $0.50/M
    assert await LlmCallStore(sessions).spent_since(datetime(2026, 12, 1, tzinfo=IST)) == (
        pytest.approx(0.0002)
    )


async def test_budget_reached_raises_before_calling_the_api(sessions):
    store = LlmCallStore(sessions)
    usage = LlmUsage(model=SONNET, input_tokens=0, output_tokens=0)
    await store.record(LlmCall(task="tailor", usage=usage, cost_usd=20.0, at=NOW))
    llm, parse = make_llm(sessions, response(Answer(text="hi")))
    with pytest.raises(BudgetExceeded):
        await llm.parse(task="score", model=HAIKU, system="s", user="u", output=Answer)
    parse.assert_not_awaited()


async def test_last_months_spend_does_not_count(sessions):
    store = LlmCallStore(sessions)
    usage = LlmUsage(model=SONNET, input_tokens=0, output_tokens=0)
    last_month = datetime(2026, 11, 30, 23, 0, tzinfo=IST)
    await store.record(LlmCall(task="tailor", usage=usage, cost_usd=25.0, at=last_month))
    just_after_midnight = datetime(2026, 12, 1, 0, 30, tzinfo=IST)
    llm, parse = make_llm(sessions, response(Answer(text="ok")), now=just_after_midnight)
    assert await llm.parse(task="score", model=HAIKU, system="s", user="u", output=Answer)
    parse.assert_awaited_once()


async def test_refusal_is_recorded_and_raised(sessions):
    llm, _ = make_llm(sessions, response(None, stop_reason="refusal"))
    with pytest.raises(LlmRefused):
        await llm.parse(task="score", model=HAIKU, system="s", user="u", output=Answer)
    assert await LlmCallStore(sessions).spent_since(datetime(2026, 12, 1, tzinfo=IST)) > 0


async def test_missing_output_is_an_error(sessions):
    llm, _ = make_llm(sessions, response(None, stop_reason="max_tokens"))
    with pytest.raises(LlmError, match="max_tokens"):
        await llm.parse(task="score", model=HAIKU, system="s", user="u", output=Answer)
