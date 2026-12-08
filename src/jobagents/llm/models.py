"""The Claude models this app uses, and what they cost."""

from dataclasses import dataclass

from jobagents.domain.llm import LlmUsage

HAIKU = "claude-haiku-5-5"  # parsing prompts, scoring, checks
SONNET = "claude-sonnet-5-5"  # writing (from M2)


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write: float


# Haiku's cache prices are estimates (0.1x and 1.25x input); the tokens involved are tiny.
PRICES: dict[str, Price] = {
    HAIKU: Price(input=0.10, output=0.50, cache_read=0.01, cache_write=0.125),
    SONNET: Price(input=2.00, output=10.00, cache_read=0.10, cache_write=2.50),
}


def cost_usd(usage: LlmUsage) -> float:
    """What a call cost. Raises KeyError for a model without a price, so spend is never
    silently counted as zero."""
    price = PRICES[usage.model]
    return (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_read_tokens * price.cache_read
        + usage.cache_write_tokens * price.cache_write
    ) / 1_000_000
