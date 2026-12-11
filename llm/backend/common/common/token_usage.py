from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def get_token_usage_total(db: AsyncSession, *, days_count: int) -> int:
    """Sum ``token_count`` over the trailing ``days_count`` days.

    ``usage_date`` carries a covering index, so this is an index-only
    range scan bounded by ``days_count`` regardless of how large
    ``admin.token_usage_events`` grows overall — older rows are never
    touched once they fall outside the window.
    """
    result = await db.execute(
        text(
            """
            SELECT COALESCE(SUM(token_count), 0) AS total
            FROM admin.token_usage_events
            WHERE usage_date >= CURRENT_DATE - (:days_count - 1) * INTERVAL '1 day'
            """
        ),
        {"days_count": days_count},
    )
    return int(result.scalar_one())
