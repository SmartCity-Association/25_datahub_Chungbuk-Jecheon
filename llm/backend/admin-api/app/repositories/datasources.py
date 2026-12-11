from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class DatasourceFilters:
    q: str | None = None
    source_type: str | None = None
    status: str | None = None
    organization_code: str | None = None
    allowed_organization_codes: tuple[str, ...] | None = None
    page: int = 1
    page_size: int = 20

    @property
    def limit(self) -> int:
        return max(1, min(self.page_size, 100))

    @property
    def offset(self) -> int:
        return (max(self.page, 1) - 1) * self.limit

    def params(self) -> dict[str, Any]:
        allowed_organization_codes = (
            list(self.allowed_organization_codes) if self.allowed_organization_codes else None
        )
        return {
            "q": self.q,
            "q_like": f"%{self.q}%" if self.q else None,
            "source_type": self.source_type,
            "status": self.status,
            "organization_code": self.organization_code,
            "allowed_organization_codes": allowed_organization_codes,
            "limit": self.limit,
            "offset": self.offset,
        }


class DatasourceRepository:
    async def list_datasources(self, db: AsyncSession, filters: DatasourceFilters) -> tuple[list[dict], int]:
        params = filters.params()
        rows_result = await db.execute(
            text(
                """
                SELECT
                    id,
                    name,
                    source_type AS type,
                    source_key,
                    organization_code,
                    status,
                    owner_department,
                    description,
                    document_count,
                    metadata,
                    integrated_at,
                    last_sync_at,
                    created_at,
                    updated_at
                FROM admin.data_sources
                WHERE (CAST(:q AS varchar) IS NULL OR name ILIKE :q_like OR source_key ILIKE :q_like)
                  AND (CAST(:source_type AS varchar) IS NULL OR source_type = CAST(:source_type AS varchar))
                  AND (CAST(:status AS varchar) IS NULL OR status = CAST(:status AS varchar))
                  AND (
                    CAST(:organization_code AS varchar) IS NULL
                    OR organization_code = CAST(:organization_code AS varchar)
                  )
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR organization_code = ANY(CAST(:allowed_organization_codes AS varchar[]))
                  )
                ORDER BY updated_at DESC, created_at DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        count_result = await db.execute(
            text(
                """
                SELECT COUNT(*) AS total
                FROM admin.data_sources
                WHERE (CAST(:q AS varchar) IS NULL OR name ILIKE :q_like OR source_key ILIKE :q_like)
                  AND (CAST(:source_type AS varchar) IS NULL OR source_type = CAST(:source_type AS varchar))
                  AND (CAST(:status AS varchar) IS NULL OR status = CAST(:status AS varchar))
                  AND (
                    CAST(:organization_code AS varchar) IS NULL
                    OR organization_code = CAST(:organization_code AS varchar)
                  )
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR organization_code = ANY(CAST(:allowed_organization_codes AS varchar[]))
                  )
                """
            ),
            params,
        )
        return [dict(row) for row in rows_result.mappings().all()], int(count_result.scalar_one() or 0)

    async def create_datasource(self, db: AsyncSession, data: dict) -> dict:
        result = await db.execute(
            text(
                """
                INSERT INTO admin.data_sources (
                    name, source_type, source_key, organization_code, status, owner_department,
                    description, metadata, integrated_at
                ) VALUES (
                    :name, :source_type, :source_key, :organization_code, :status, :owner_department,
                    :description, CAST(:metadata AS JSONB), COALESCE(:integrated_at, NOW())
                )
                RETURNING
                    id,
                    name,
                    source_type AS type,
                    source_key,
                    organization_code,
                    status,
                    owner_department,
                    description,
                    document_count,
                    metadata,
                    integrated_at,
                    last_sync_at,
                    created_at,
                    updated_at
                """
            ),
            {
                **data,
                "metadata": json.dumps(data.get("metadata") or {}, ensure_ascii=False),
            },
        )
        return dict(result.mappings().one())

    async def get_datasource(self, db: AsyncSession, datasource_id: UUID) -> dict | None:
        result = await db.execute(
            text(
                """
                SELECT
                    id,
                    name,
                    source_type AS type,
                    source_key,
                    organization_code,
                    status,
                    owner_department,
                    description,
                    document_count,
                    metadata,
                    integrated_at,
                    last_sync_at,
                    created_at,
                    updated_at
                FROM admin.data_sources
                WHERE id = :datasource_id
                """
            ),
            {"datasource_id": datasource_id},
        )
        row = result.mappings().first()
        return dict(row) if row else None

    async def create_run(self, db: AsyncSession, datasource_id: UUID, *, job_id: str | None = None) -> dict:
        result = await db.execute(
            text(
                """
                INSERT INTO admin.data_source_runs (data_source_id, job_id, status, started_at)
                VALUES (:data_source_id, :job_id, 'queued', NOW())
                RETURNING
                    id,
                    data_source_id,
                    job_id,
                    status,
                    total_items,
                    success_items,
                    failed_items,
                    metadata,
                    started_at,
                    finished_at,
                    created_at,
                    updated_at
                """
            ),
            {"data_source_id": datasource_id, "job_id": job_id},
        )
        return dict(result.mappings().one())
