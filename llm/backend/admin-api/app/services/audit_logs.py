from __future__ import annotations

from datetime import datetime

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.audit_logs import AuditLogFilters, AuditLogRepository
from app.security.admin_auth import AdminUser


class AuditLogService:
    def __init__(self, repository: AuditLogRepository | None = None) -> None:
        self.repository = repository or AuditLogRepository()

    async def list_audit_logs(
        self,
        db: AsyncSession,
        *,
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        actor_user_id: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict], int]:
        filters = AuditLogFilters(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            actor_user_id=actor_user_id,
            created_from=created_from,
            created_to=created_to,
            page=page,
            page_size=page_size,
        )
        return await self.repository.list_audit_logs(db, filters)

    async def record(
        self,
        db: AsyncSession,
        *,
        actor: AdminUser,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        request: Request | None = None,
        metadata: dict | None = None,
    ) -> dict:
        return await self.repository.create_audit_log(
            db,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=_client_ip(request),
            user_agent=request.headers.get("user-agent") if request else None,
            metadata=metadata,
        )


def _client_ip(request: Request | None) -> str | None:
    if request is None:
        return None
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",", maxsplit=1)[0].strip()
    return request.client.host if request.client else None


audit_log_service = AuditLogService()
