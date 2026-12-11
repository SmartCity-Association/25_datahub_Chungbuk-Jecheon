from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class AuditLogFilters:
    action: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    actor_user_id: str | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None
    page: int = 1
    page_size: int = 20

    @property
    def limit(self) -> int:
        return max(1, min(self.page_size, 100))

    @property
    def offset(self) -> int:
        return (max(self.page, 1) - 1) * self.limit

    def params(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "actor_user_id": self.actor_user_id,
            "created_from": self.created_from,
            "created_to": self.created_to,
            "limit": self.limit,
            "offset": self.offset,
        }


class AuditLogRepository:
    async def list_audit_logs(self, db: AsyncSession, filters: AuditLogFilters) -> tuple[list[dict], int]:
        params = filters.params()
        rows_result = await db.execute(
            text(
                """
                SELECT
                    id,
                    actor_user_id,
                    actor_role,
                    action,
                    resource_type,
                    resource_id,
                    ip_address,
                    user_agent,
                    metadata,
                    created_at
                FROM admin.audit_logs
                WHERE (CAST(:action AS varchar) IS NULL OR action = CAST(:action AS varchar))
                  AND (CAST(:resource_type AS varchar) IS NULL OR resource_type = CAST(:resource_type AS varchar))
                  AND (CAST(:resource_id AS varchar) IS NULL OR resource_id = CAST(:resource_id AS varchar))
                  AND (CAST(:actor_user_id AS varchar) IS NULL OR actor_user_id = CAST(:actor_user_id AS varchar))
                  AND (CAST(:created_from AS timestamptz) IS NULL OR created_at >= CAST(:created_from AS timestamptz))
                  AND (CAST(:created_to AS timestamptz) IS NULL OR created_at <= CAST(:created_to AS timestamptz))
                ORDER BY created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        count_result = await db.execute(
            text(
                """
                SELECT COUNT(*) AS total
                FROM admin.audit_logs
                WHERE (CAST(:action AS varchar) IS NULL OR action = CAST(:action AS varchar))
                  AND (CAST(:resource_type AS varchar) IS NULL OR resource_type = CAST(:resource_type AS varchar))
                  AND (CAST(:resource_id AS varchar) IS NULL OR resource_id = CAST(:resource_id AS varchar))
                  AND (CAST(:actor_user_id AS varchar) IS NULL OR actor_user_id = CAST(:actor_user_id AS varchar))
                  AND (CAST(:created_from AS timestamptz) IS NULL OR created_at >= CAST(:created_from AS timestamptz))
                  AND (CAST(:created_to AS timestamptz) IS NULL OR created_at <= CAST(:created_to AS timestamptz))
                """
            ),
            params,
        )
        return [dict(row) for row in rows_result.mappings().all()], int(count_result.scalar_one() or 0)

    async def create_audit_log(
        self,
        db: AsyncSession,
        *,
        actor_user_id: str | None,
        actor_role: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        result = await db.execute(
            text(
                """
                INSERT INTO admin.audit_logs (
                    actor_user_id,
                    actor_role,
                    action,
                    resource_type,
                    resource_id,
                    ip_address,
                    user_agent,
                    metadata
                ) VALUES (
                    :actor_user_id,
                    :actor_role,
                    :action,
                    :resource_type,
                    :resource_id,
                    :ip_address,
                    :user_agent,
                    CAST(:metadata AS JSONB)
                )
                RETURNING
                    id,
                    actor_user_id,
                    actor_role,
                    action,
                    resource_type,
                    resource_id,
                    ip_address,
                    user_agent,
                    metadata,
                    created_at
                """
            ),
            {
                "actor_user_id": actor_user_id,
                "actor_role": actor_role,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "metadata": json.dumps(metadata or {}, ensure_ascii=False),
            },
        )
        return dict(result.mappings().one())
