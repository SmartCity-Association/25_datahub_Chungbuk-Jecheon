# SQL remains vertically aligned with the report contract.
# ruff: noqa: E501

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_NUMERIC = r"^[0-9]+([.][0-9]+)?$"


class LlmQualityReportRepository:
    async def get_summary(
        self,
        db: AsyncSession,
        *,
        tenant_id: str,
        current_start: datetime,
        current_end: datetime,
        previous_start: datetime,
        previous_end: datetime,
        allowed_organization_codes: tuple[str, ...] | None = None,
    ) -> dict[str, Any]:
        result = await db.execute(
            text(
                f"""
                WITH rows AS (
                    SELECT
                        m.id,
                        m.created_at,
                        m.status,
                        m.request_message_id,
                        m.error_provider,
                        m.error_code,
                        m.response_metadata AS meta,
                        CASE WHEN m.response_metadata ->> 'quality_schema_version' ~ '^[0-9]+$'
                             THEN (m.response_metadata ->> 'quality_schema_version')::integer END AS schema_version,
                        CASE WHEN m.response_metadata ->> 'hallucination_score' ~ '{_NUMERIC}'
                             THEN (m.response_metadata ->> 'hallucination_score')::double precision END AS score,
                        CASE WHEN m.response_metadata ->> 'hallucination_threshold' ~ '{_NUMERIC}'
                             THEN (m.response_metadata ->> 'hallucination_threshold')::double precision END AS threshold,
                        CASE WHEN m.response_metadata ->> 'is_blocked' IN ('true','false')
                             THEN (m.response_metadata ->> 'is_blocked')::boolean END AS blocked,
                        CASE WHEN m.response_metadata ->> 'answer_empty' IN ('true','false')
                             THEN (m.response_metadata ->> 'answer_empty')::boolean END AS answer_empty,
                        CASE WHEN m.response_metadata ->> 'retrieval_empty' IN ('true','false')
                             THEN (m.response_metadata ->> 'retrieval_empty')::boolean END AS retrieval_empty,
                        CASE WHEN m.response_metadata ->> 'retrieval_executed' IN ('true','false')
                             THEN (m.response_metadata ->> 'retrieval_executed')::boolean END AS retrieval_executed,
                        CASE WHEN m.response_metadata ->> 'is_fallback' IN ('true','false')
                             THEN (m.response_metadata ->> 'is_fallback')::boolean END AS is_fallback,
                        CASE WHEN m.response_metadata ->> 'hit_count' ~ '^[0-9]+$'
                             THEN (m.response_metadata ->> 'hit_count')::integer END AS hit_count,
                        CASE WHEN m.response_metadata ->> 'source_count' ~ '^[0-9]+$'
                             THEN (m.response_metadata ->> 'source_count')::integer END AS source_count,
                        CASE WHEN m.response_metadata ->> 'rewrite_count' ~ '^[0-9]+$'
                             THEN (m.response_metadata ->> 'rewrite_count')::integer END AS rewrite_count,
                        CASE WHEN m.response_metadata ->> 'regenerate_count' ~ '^[0-9]+$'
                             THEN (m.response_metadata ->> 'regenerate_count')::integer END AS regenerate_count,
                        NULLIF(m.response_metadata ->> 'model_version', '') AS model_version,
                        NULLIF(m.response_metadata ->> 'rag_workflow_version', '') AS workflow_version,
                        NULLIF(m.response_metadata ->> 'prompt_version', '') AS prompt_version,
                        NULLIF(m.response_metadata ->> 'organization_code', '') AS organization_code
                    FROM chat_messages m
                    JOIN chat_sessions s ON s.id = m.session_id
                    WHERE s.tenant_id = :tenant_id
                      AND m.role = 'assistant'
                      AND m.created_at >= :previous_start
                      AND m.created_at < :current_end
                      AND (
                        CAST(:allowed_organization_codes AS varchar[]) IS NULL
                        OR NULLIF(m.response_metadata ->> 'organization_code', '')
                           = ANY(CAST(:allowed_organization_codes AS varchar[]))
                      )
                ), classified AS (
                    SELECT *,
                        status IN ('completed','failed')
                          AND schema_version >= 1
                          AND blocked IS NOT NULL AND answer_empty IS NOT NULL
                          AND retrieval_empty IS NOT NULL AND retrieval_executed IS NOT NULL
                          AND is_fallback IS NOT NULL
                          AND hit_count IS NOT NULL AND source_count IS NOT NULL
                          AND rewrite_count IS NOT NULL AND regenerate_count IS NOT NULL
                          AND model_version IS NOT NULL AND workflow_version IS NOT NULL
                          AS metadata_valid,
                        status = 'failed' OR (status = 'completed' AND answer_empty = true) AS failure
                    FROM rows
                ), scoped AS (
                    SELECT *,
                        metadata_valid AND blocked = false AS eligible,
                        metadata_valid AND status = 'completed' AND blocked = false AND is_fallback = false
                          AND answer_empty = false AND retrieval_empty = false
                          AND score IS NOT NULL AND threshold IS NOT NULL AS evaluated,
                        metadata_valid AND status = 'completed' AND blocked = false AND is_fallback = false
                          AND answer_empty = false AND retrieval_empty = false
                          AND score IS NOT NULL AND threshold IS NOT NULL
                          AND score < threshold AS ungrounded
                    FROM classified
                )
                SELECT
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND eligible) AS eligible_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND evaluated) AS evaluated_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND eligible
                      AND status = 'completed' AND is_fallback = false AND answer_empty = false)
                      AS completed_non_fallback_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND blocked = true) AS blocked_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND (
                      status IS NULL OR status NOT IN ('completed','failed') OR COALESCE(schema_version, 0) < 1
                    )) AS legacy_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND eligible AND failure) AS failure_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND ungrounded) AS ungrounded_count,
                    COUNT(*) FILTER (WHERE created_at >= :previous_start AND created_at < :previous_end AND eligible AND failure) AS previous_failure_count,
                    COUNT(*) FILTER (WHERE created_at >= :previous_start AND created_at < :previous_end AND ungrounded) AS previous_ungrounded_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND schema_version >= 1 AND (
                        metadata_valid IS NOT TRUE OR
                        (score IS NOT NULL AND threshold IS NULL)
                    )) AS inconsistent_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND schema_version >= 1 AND request_message_id IS NULL) AS missing_link_count,
                    ARRAY_AGG(DISTINCT threshold) FILTER (WHERE created_at >= :current_start AND evaluated) AS thresholds,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND eligible AND failure
                      AND error_provider = 'llm' AND error_code = 'timeout') AS llm_timeout_failure_count,
                    COUNT(*) FILTER (WHERE created_at >= :current_start AND ungrounded
                      AND source_count <= 1) AS low_source_ungrounded_count,
                    COALESCE((
                      SELECT COUNT(*) FROM scoped v
                      WHERE v.created_at >= :current_start AND v.eligible AND v.failure
                      GROUP BY v.model_version, v.prompt_version ORDER BY COUNT(*) DESC LIMIT 1
                    ), 0) AS dominant_failure_version_count,
                    COALESCE((
                      SELECT COUNT(*) FROM scoped v
                      WHERE v.created_at >= :current_start AND v.ungrounded
                      GROUP BY v.model_version, v.prompt_version ORDER BY COUNT(*) DESC LIMIT 1
                    ), 0) AS dominant_ungrounded_version_count
                FROM scoped
                """
            ),
            {
                "tenant_id": tenant_id,
                "current_start": current_start,
                "current_end": current_end,
                "previous_start": previous_start,
                "previous_end": previous_end,
                "allowed_organization_codes": (
                    list(allowed_organization_codes) if allowed_organization_codes is not None else None
                ),
            },
        )
        return dict(result.mappings().one())

    async def count_entries(self, db: AsyncSession, **params: Any) -> int:
        result = await db.execute(text(self._entries_sql(count=True)), params)
        return int(result.scalar_one() or 0)

    async def list_entries(self, db: AsyncSession, **params: Any) -> list[dict[str, Any]]:
        result = await db.execute(text(self._entries_sql(count=False)), params)
        return [dict(row) for row in result.mappings().all()]

    @staticmethod
    def _entries_sql(*, count: bool) -> str:
        select_clause = (
            "COUNT(*)"
            if count
            else f"""
            m.id, request.content AS question,
            CASE WHEN m.response_metadata ->> 'hallucination_score' ~ '{_NUMERIC}'
                 THEN (m.response_metadata ->> 'hallucination_score')::double precision END AS final_score,
            m.created_at AS occurred_at
        """
        )
        pagination = "" if count else " ORDER BY m.created_at DESC, m.id DESC OFFSET :offset LIMIT :limit"
        return f"""
            SELECT {select_clause}
            FROM chat_messages m
            JOIN chat_sessions s ON s.id = m.session_id
            LEFT JOIN chat_messages request ON request.id = m.request_message_id
              AND request.role = 'user' AND request.session_id = m.session_id
            WHERE s.tenant_id = :tenant_id
              AND m.role = 'assistant' AND m.status IN ('completed','failed')
              AND m.created_at >= :month_start AND m.created_at < :month_end
              AND m.response_metadata ->> 'quality_schema_version' ~ '^[0-9]+$'
              AND (m.response_metadata ->> 'quality_schema_version')::integer >= 1
              AND m.response_metadata ->> 'is_blocked' = 'false'
              AND m.response_metadata ->> 'is_fallback' = 'false'
              AND m.response_metadata ->> 'answer_empty' IN ('true','false')
              AND m.response_metadata ->> 'retrieval_executed' IN ('true','false')
              AND m.response_metadata ->> 'retrieval_empty' IN ('true','false')
              AND m.response_metadata ->> 'hit_count' ~ '^[0-9]+$'
              AND m.response_metadata ->> 'source_count' ~ '^[0-9]+$'
              AND m.response_metadata ->> 'rewrite_count' ~ '^[0-9]+$'
              AND m.response_metadata ->> 'regenerate_count' ~ '^[0-9]+$'
              AND NULLIF(m.response_metadata ->> 'model_version', '') IS NOT NULL
              AND NULLIF(m.response_metadata ->> 'rag_workflow_version', '') IS NOT NULL
              AND (
                CAST(:allowed_organization_codes AS varchar[]) IS NULL
                OR NULLIF(m.response_metadata ->> 'organization_code', '')
                   = ANY(CAST(:allowed_organization_codes AS varchar[]))
              )
              AND (
                (:quality_type = 'answer_failure' AND (
                    m.status = 'failed' OR (m.status = 'completed' AND m.response_metadata ->> 'answer_empty' = 'true')
                )) OR
                (:quality_type = 'ungrounded' AND m.status = 'completed'
                    AND m.response_metadata ->> 'answer_empty' = 'false'
                    AND m.response_metadata ->> 'retrieval_empty' = 'false'
                    AND m.response_metadata ->> 'hallucination_score' ~ '{_NUMERIC}'
                    AND m.response_metadata ->> 'hallucination_threshold' ~ '{_NUMERIC}'
                    AND (m.response_metadata ->> 'hallucination_score')::double precision
                      < (m.response_metadata ->> 'hallucination_threshold')::double precision
                )
              )
            {pagination}
        """
