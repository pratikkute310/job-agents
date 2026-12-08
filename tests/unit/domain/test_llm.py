from datetime import UTC, datetime

from jobagents.domain.llm import LlmCall, LlmUsage


def test_llm_call_holds_usage_and_cost():
    usage = LlmUsage(model="claude-haiku-5-5", input_tokens=1000, output_tokens=200)
    call = LlmCall(task="score", usage=usage, cost_usd=0.0002, at=datetime(2026, 12, 9, tzinfo=UTC))
    assert (call.usage.cache_read_tokens, call.usage.cache_write_tokens) == (0, 0)
