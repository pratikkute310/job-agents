from datetime import UTC, datetime

import pytest

from jobagents.domain.llm import LlmCall, LlmUsage
from jobagents.storage.llm_calls import LlmCallStore

START = datetime(2026, 12, 1, tzinfo=UTC)


def call(cost: float, at: datetime) -> LlmCall:
    usage = LlmUsage(model="claude-haiku-5-5", input_tokens=100, output_tokens=10)
    return LlmCall(task="score", usage=usage, cost_usd=cost, at=at)


async def test_spent_since_sums_only_calls_after_start(sessions):
    store = LlmCallStore(sessions)
    assert await store.spent_since(START) == 0.0
    await store.record(call(0.5, datetime(2026, 11, 30, 23, 59, tzinfo=UTC)))
    await store.record(call(0.25, START))
    await store.record(call(0.125, datetime(2026, 12, 9, tzinfo=UTC)))
    assert await store.spent_since(START) == pytest.approx(0.375)
