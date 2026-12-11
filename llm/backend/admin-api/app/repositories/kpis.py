from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from common.kpi_events import record_kpi_event
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class KpiScope:
    allowed_organization_codes: tuple[str, ...] | None = None

    def params(self) -> dict[str, Any]:
        return {
            "allowed_organization_codes": (
                list(self.allowed_organization_codes) if self.allowed_organization_codes else None
            )
        }


class KpiRepository:
    """Read KPI source data from existing chat and ingest metadata tables."""

    async def get_conversation_answer_metrics(self, db: AsyncSession, tenant_id: str, scope: KpiScope) -> dict:
        organization_codes = scope.allowed_organization_codes
        aliases = {"chungbuk": "chungbuk-do", "jecheon": "jecheon-si"}
        result = await db.execute(
            text(
                """
                SELECT COUNT(DISTINCT answer.request_message_id) AS completed_count,
                       MAX(answer.created_at) AS last_completed_at
                FROM chat_messages AS answer
                JOIN chat_sessions AS session ON session.id = answer.session_id
                JOIN chat_messages AS question ON question.id = answer.request_message_id
                    AND question.session_id = session.id
                    AND question.role = 'user'
                WHERE session.tenant_id = :tenant_id
                  AND session.session_type = 'CONVERSATION'
                  AND session.admin_id IS NULL
                  AND answer.role = 'assistant'
                  AND answer.status = 'completed'
                  AND btrim(answer.content) <> ''
                  AND answer.response_metadata ->> 'is_fallback' = 'false'
                  AND answer.response_metadata ->> 'is_blocked' = 'false'
                  AND answer.response_metadata ->> 'answer_empty' = 'false'
                  AND (
                      answer.response_metadata -> 'nl2sql' ->> 'status' IS NULL
                      OR answer.response_metadata -> 'nl2sql' ->> 'status' = 'success'
                  )
                  AND (
                      CAST(:allowed_organization_codes AS varchar[]) IS NULL
                      OR answer.response_metadata ->> 'organization_code'
                         = ANY(CAST(:allowed_organization_codes AS varchar[]))
                  )
                """
            ),
            {
                "tenant_id": tenant_id,
                "allowed_organization_codes": (
                    [aliases.get(code, code) for code in organization_codes] if organization_codes is not None else None
                ),
            },
        )
        return dict(result.mappings().one())

    async def get_user_metrics(self, db: AsyncSession, scope: KpiScope | None = None) -> dict:
        _ = scope
        result = await db.execute(
            text(
                """
                SELECT
                    COUNT(DISTINCT user_id) FILTER (WHERE user_id IS NOT NULL) AS unique_users,
                    COUNT(*) AS total_sessions,
                    MAX(created_at) AS last_session_at
                FROM chat_sessions
                """
            )
        )
        return dict(result.mappings().one())

    async def get_completed_event_metrics(
        self,
        db: AsyncSession,
        event_types: tuple[str, ...],
        scope: KpiScope | None = None,
    ) -> dict:
        _ = scope
        params = {
            "event_types": list(event_types),
        }
        result = await db.execute(
            text(
                """
                SELECT
                    COUNT(*) AS completed_count,
                    MAX(occurred_at) AS last_completed_at
                FROM admin.kpi_events
                WHERE event_type = ANY(CAST(:event_types AS varchar[]))
                """
            ),
            params,
        )
        return dict(result.mappings().one())

    async def get_public_data_metrics(self, db: AsyncSession, scope: KpiScope | None = None) -> dict:
        params = (scope or KpiScope()).params()
        result = await db.execute(
            text(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status = 'active') AS integrated_source_types,
                    COALESCE(SUM(document_count) FILTER (WHERE status = 'active'), 0) AS integrated_documents,
                    MAX(integrated_at) FILTER (WHERE status = 'active') AS last_integrated_at
                FROM admin.data_sources
                WHERE source_type IN ('public_api', 'public_file', 'administrative_data')
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR organization_code = ANY(CAST(:allowed_organization_codes AS varchar[]))
                  )
                """
            ),
            params,
        )
        return dict(result.mappings().one())

    async def create_event(self, db: AsyncSession, data: dict) -> dict:
        return await record_kpi_event(
            db,
            event_type=data["event_type"],
            event_key=data.get("event_key"),
            user_id=data.get("user_id"),
            department=data.get("department"),
            subject_type=data.get("subject_type"),
            subject_id=data.get("subject_id"),
            metadata=data.get("metadata"),
            occurred_at=data.get("occurred_at"),
        )
