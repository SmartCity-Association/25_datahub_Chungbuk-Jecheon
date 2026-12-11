from __future__ import annotations

from pydantic import BaseModel


class TokenUsageResponse(BaseModel):
    limit_value: int
    current_usage: int
    usage_percent: float
