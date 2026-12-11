from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.datasources import DatasourceFilters, DatasourceRepository
from app.security.admin_auth import AdminUser


class DatasourceService:
    def __init__(self, repository: DatasourceRepository | None = None) -> None:
        self.repository = repository or DatasourceRepository()

    async def list_datasources(
        self,
        db: AsyncSession,
        filters: DatasourceFilters,
        actor: AdminUser | None = None,
    ) -> tuple[list[dict], int]:
        scoped_filters = self._with_actor_scope(filters, actor)
        return await self.repository.list_datasources(db, scoped_filters)

    async def create_datasource(self, db: AsyncSession, data: dict, actor: AdminUser | None = None) -> dict:
        organization_code = self._resolve_write_organization_code(data.get("organization_code"), actor)
        payload = {
            "name": data["name"],
            "source_type": data["type"],
            "source_key": data["source_key"],
            "organization_code": organization_code,
            "status": data.get("status") or "active",
            "owner_department": data.get("owner_department"),
            "description": data.get("description"),
            "metadata": data.get("metadata") or {},
            "integrated_at": data.get("integrated_at"),
        }
        return await self.repository.create_datasource(db, payload)

    async def get_datasource_or_404(
        self,
        db: AsyncSession,
        datasource_id: UUID,
        actor: AdminUser | None = None,
    ) -> dict:
        datasource = await self.repository.get_datasource(db, datasource_id)
        if datasource is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="데이터소스를 찾을 수 없습니다.")
        if not self._can_access_organization(datasource.get("organization_code"), actor):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="데이터소스를 찾을 수 없습니다.")
        return datasource

    async def start_sync(self, db: AsyncSession, datasource_id: UUID, actor: AdminUser | None = None) -> dict:
        await self.get_datasource_or_404(db, datasource_id, actor)
        return await self.repository.create_run(db, datasource_id)

    def _with_actor_scope(self, filters: DatasourceFilters, actor: AdminUser | None) -> DatasourceFilters:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return filters
        allowed_codes = actor.organization_codes
        organization_code = filters.organization_code
        if organization_code and organization_code not in allowed_codes:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization scope is not allowed")
        return DatasourceFilters(
            q=filters.q,
            source_type=filters.source_type,
            status=filters.status,
            organization_code=organization_code,
            allowed_organization_codes=allowed_codes,
            page=filters.page,
            page_size=filters.page_size,
        )

    def _resolve_write_organization_code(self, organization_code: str | None, actor: AdminUser | None) -> str | None:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return organization_code
        if organization_code:
            if organization_code not in actor.organization_codes:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization scope is not allowed")
            return organization_code
        if len(actor.organization_codes) == 1:
            return actor.organization_codes[0]
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="organization_code is required")

    def _can_access_organization(self, organization_code: str | None, actor: AdminUser | None) -> bool:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return True
        return bool(organization_code and organization_code in actor.organization_codes)


datasource_service = DatasourceService()
