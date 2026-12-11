from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

ALLOWED_KPI_EVENT_TYPES = frozenset(
    {
        "settlement_info_answer_completed",
        "settlement_recommendation_explanation_completed",
        "tourism_answer_completed",
        "tourism_recommendation_completed",
    }
)

_INTENT_TO_EVENT_TYPE = {
    "settlement_info": "settlement_info_answer_completed",
    "settlement_recommendation_explanation": "settlement_recommendation_explanation_completed",
    "tourism_info": "tourism_answer_completed",
    "tourism_recommendation": "tourism_recommendation_completed",
}


def validate_kpi_event_type(event_type: str) -> str:
    if event_type not in ALLOWED_KPI_EVENT_TYPES:
        allowed = ", ".join(sorted(ALLOWED_KPI_EVENT_TYPES))
        raise ValueError(f"Unsupported KPI event_type: {event_type}. Allowed: {allowed}")
    return event_type


def infer_kpi_event_type(metadata: dict[str, Any] | None) -> str | None:
    """Return a KPI event type only when upstream metadata explicitly marks the intent."""
    if not metadata:
        return None

    explicit_event_type = metadata.get("kpi_event_type")
    if isinstance(explicit_event_type, str):
        return validate_kpi_event_type(explicit_event_type)

    for key in ("intent", "category"):
        value = metadata.get(key)
        if isinstance(value, str) and value in _INTENT_TO_EVENT_TYPE:
            return _INTENT_TO_EVENT_TYPE[value]
    return None


async def record_kpi_event(
    db: AsyncSession,
    *,
    event_type: str,
    event_key: str | None = None,
    user_id: str | None = None,
    department: str | None = None,
    subject_type: str | None = None,
    subject_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
) -> dict:
    """Append an LLM KPI event without coupling producers to admin-api services."""
    validate_kpi_event_type(event_type)
    async with db.begin_nested():
        result = await db.execute(
            text(
                """
                INSERT INTO admin.kpi_events (
                    event_type,
                    event_key,
                    user_id,
                    department,
                    subject_type,
                    subject_id,
                    metadata,
                    occurred_at
                ) VALUES (
                    :event_type,
                    :event_key,
                    :user_id,
                    :department,
                    :subject_type,
                    :subject_id,
                    CAST(:metadata AS JSONB),
                    COALESCE(:occurred_at, NOW())
                )
                ON CONFLICT (event_key) WHERE event_key IS NOT NULL DO UPDATE SET
                    event_type = EXCLUDED.event_type
                RETURNING
                    id,
                    event_type,
                    event_key,
                    user_id,
                    department,
                    subject_type,
                    subject_id,
                    metadata,
                    occurred_at,
                    created_at
                """
            ),
            {
                "event_type": event_type,
                "event_key": event_key,
                "user_id": user_id,
                "department": department,
                "subject_type": subject_type,
                "subject_id": subject_id,
                "metadata": json.dumps(metadata or {}, ensure_ascii=False),
                "occurred_at": occurred_at,
            },
        )
        return dict(result.mappings().one())
