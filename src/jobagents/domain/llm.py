"""Claude usage and cost, as logged for every call."""

from datetime import datetime

from pydantic import BaseModel


class LlmUsage(BaseModel):
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


class LlmCall(BaseModel):
    task: str  # "parse_prompt", "score", ...
    usage: LlmUsage
    cost_usd: float
    at: datetime
