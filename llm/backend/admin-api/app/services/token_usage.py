from __future__ import annotations

from common.token_usage import get_token_usage_total
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, settings


class TokenUsageService:
    def __init__(self, app_settings: Settings | None = None) -> None:
        self.settings = app_settings or settings

    async def get_usage(self, db: AsyncSession) -> dict:
        days_count = self.settings.days_count
        limit_value = self.settings.limit_value

        current_usage = await get_token_usage_total(db, days_count=days_count)
        usage_percent = round(current_usage / limit_value * 100, 2) if limit_value > 0 else 0.0

        return {
            "limit_value": limit_value,
            "current_usage": current_usage,
            "usage_percent": usage_percent,
        }


token_usage_service = TokenUsageService()
