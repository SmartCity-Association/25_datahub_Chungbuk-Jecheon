from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class FeedbackReportRepository:
    async def get_summary_counts(
        self,
        db: AsyncSession,
        *,
        tenant_id: str,
        month_start: datetime,
        next_month_start: datetime,
        previous_month_start: datetime,
    ) -> dict[str, Any]:
        result = await db.execute(
            text(
                """
                SELECT
                    COUNT(*) FILTER (
                        WHERE f.created_at >= :month_start
                          AND f.created_at < :next_month_start
                    ) AS total_feedbacks,
                    COUNT(*) FILTER (
                        WHERE f.rating = 'like'
                          AND f.created_at >= :month_start
                          AND f.created_at < :next_month_start
                    ) AS total_likes,
                    COUNT(*) FILTER (
                        WHERE f.rating = 'dislike'
                          AND f.created_at >= :month_start
                          AND f.created_at < :next_month_start
                    ) AS total_dislikes,
                    COUNT(*) FILTER (
                        WHERE f.created_at >= :previous_month_start
                          AND f.created_at < :month_start
                    ) AS previous_month_feedbacks,
                    COUNT(*) FILTER (
                        WHERE f.rating = 'dislike'
                          AND f.created_at >= :previous_month_start
                          AND f.created_at < :month_start
                    ) AS previous_month_dislikes
                FROM feedbacks AS f
                JOIN chat_messages AS m ON m.id = f.message_id
                JOIN chat_sessions AS s ON s.id = m.session_id
                WHERE s.tenant_id = :tenant_id
                  AND f.created_at >= :previous_month_start
                  AND f.created_at < :next_month_start
                """
            ),
            {
                "tenant_id": tenant_id,
                "month_start": month_start,
                "next_month_start": next_month_start,
                "previous_month_start": previous_month_start,
            },
        )
        return dict(result.mappings().one())

    async def get_reason_counts(
        self,
        db: AsyncSession,
        *,
        tenant_id: str,
        month_start: datetime,
        next_month_start: datetime,
    ) -> list[dict[str, Any]]:
        result = await db.execute(
            text(
                """
                SELECT reason, COUNT(*) AS count
                FROM feedbacks AS f
                JOIN chat_messages AS m ON m.id = f.message_id
                JOIN chat_sessions AS s ON s.id = m.session_id
                CROSS JOIN LATERAL unnest(
                    COALESCE(f.dislike_reasons, ARRAY['other']::text[])
                ) AS reason
                WHERE s.tenant_id = :tenant_id
                  AND f.rating = 'dislike'
                  AND f.created_at >= :month_start
                  AND f.created_at < :next_month_start
                GROUP BY reason
                """
            ),
            {
                "tenant_id": tenant_id,
                "month_start": month_start,
                "next_month_start": next_month_start,
            },
        )
        return [dict(row) for row in result.mappings().all()]

    async def count_entries(
        self,
        db: AsyncSession,
        *,
        tenant_id: str,
        month_start: datetime,
        next_month_start: datetime,
        reason: str | None,
    ) -> int:
        result = await db.execute(
            text(
                """
                SELECT COUNT(*)
                FROM feedbacks AS f
                JOIN chat_messages AS m ON m.id = f.message_id
                JOIN chat_sessions AS s ON s.id = m.session_id
                WHERE s.tenant_id = :tenant_id
                  AND f.rating = 'dislike'
                  AND f.created_at >= :month_start
                  AND f.created_at < :next_month_start
                  AND (
                    CAST(:reason AS text) IS NULL
                    OR COALESCE(f.dislike_reasons, ARRAY['other']::text[])
                       @> ARRAY[CAST(:reason AS text)]
                  )
                """
            ),
            self._entry_params(tenant_id, month_start, next_month_start, reason),
        )
        return int(result.scalar_one() or 0)

    async def list_entries(
        self,
        db: AsyncSession,
        *,
        tenant_id: str,
        month_start: datetime,
        next_month_start: datetime,
        reason: str | None,
        offset: int | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        pagination = ""
        params = self._entry_params(tenant_id, month_start, next_month_start, reason)
        if offset is not None and limit is not None:
            pagination = " OFFSET :offset LIMIT :limit"
            params.update({"offset": offset, "limit": limit})

        result = await db.execute(
            text(
                """
                SELECT
                    f.id,
                    f.message_id,
                    m.session_id,
                    s.tenant_id,
                    f.user_id,
                    f.rating,
                    COALESCE(f.dislike_reasons, ARRAY['other']::text[]) AS dislike_reasons,
                    f.comment,
                    m.response_metadata ->> 'langfuse_trace_id' AS langfuse_trace_id,
                    m.response_metadata ->> 'model_version' AS model,
                    m.response_metadata -> 'prompt_versions' AS prompt_versions,
                    CASE
                        WHEN (m.response_metadata ->> 'processing_time_ms') ~ '^[0-9]+([.][0-9]+)?$'
                        THEN (m.response_metadata ->> 'processing_time_ms')::double precision
                        ELSE NULL
                    END AS response_time_ms,
                    m.created_at AS assistant_created_at,
                    f.created_at
                FROM feedbacks AS f
                JOIN chat_messages AS m ON m.id = f.message_id
                JOIN chat_sessions AS s ON s.id = m.session_id
                WHERE s.tenant_id = :tenant_id
                  AND f.rating = 'dislike'
                  AND f.created_at >= :month_start
                  AND f.created_at < :next_month_start
                  AND (
                    CAST(:reason AS text) IS NULL
                    OR COALESCE(f.dislike_reasons, ARRAY['other']::text[])
                       @> ARRAY[CAST(:reason AS text)]
                  )
                ORDER BY f.created_at DESC, f.id DESC
                """
                + pagination
            ),
            params,
        )
        return [
            {**row, "prompt_versions": self._prompt_versions(row["prompt_versions"])}
            for row in result.mappings().all()
        ]

    @staticmethod
    def _prompt_versions(value: Any) -> dict[str, Any]:
        # raw text 쿼리에서 asyncpg는 JSONB를 문자열로 돌려준다.
        parsed = json.loads(value) if isinstance(value, str) else value
        return parsed if isinstance(parsed, dict) else {}

    @staticmethod
    def _entry_params(
        tenant_id: str,
        month_start: datetime,
        next_month_start: datetime,
        reason: str | None,
    ) -> dict[str, Any]:
        return {
            "tenant_id": tenant_id,
            "month_start": month_start,
            "next_month_start": next_month_start,
            "reason": reason,
        }
