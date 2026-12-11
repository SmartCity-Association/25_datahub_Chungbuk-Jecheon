from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

_CHAT_UPLOAD_DATA_SOURCE_TYPE = "chat_upload"

_ORGANIZATION_CODE_EXPR = "organization_code"
_TENANT_ID_EXPR = "tenant_id"


@dataclass(frozen=True)
class DocumentFilters:
    q: str | None = None
    status: str | None = None
    data_source_type: str | None = None
    # "rag" | "nl2sql" | "datamart" | None — groups by pipeline regardless of the
    # specific data_source_type value (RAG rows carry admin-chosen categories like
    # "public_file", never the literal "rag"; only nl2sql/datamart rows are fixed).
    # Distinct from data_source_type above, which matches one exact value.
    filter: str | None = None
    access_scope: str | None = None
    is_conversation: bool | None = None
    conversation_id: UUID | None = None
    conversation_admin_id: str | None = None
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
        # 파일명에서 온 제목은 NFD(자모 분리)로 저장될 수 있다. 검색어와 제목을
        # 모두 NFC로 맞춰 비교해야 화면에 같은 글자로 보이는 제목이 검색된다.
        q = unicodedata.normalize("NFC", self.q) if self.q else None
        q_like = f"%{q}%" if q else None
        allowed_organization_codes = list(self.allowed_organization_codes) if self.allowed_organization_codes else None
        return {
            "q": q,
            "q_like": q_like,
            "status": self.status,
            "data_source_type": self.data_source_type,
            "filter": self.filter,
            "access_scope": self.access_scope,
            "is_conversation": self.is_conversation,
            "conversation_id": self.conversation_id,
            "conversation_admin_id": self.conversation_admin_id,
            "tenant_id": settings.tenant_id,
            "excluded_default_data_source_type": _CHAT_UPLOAD_DATA_SOURCE_TYPE,
            "organization_code": self.organization_code,
            "allowed_organization_codes": allowed_organization_codes,
            "limit": self.limit,
            "offset": self.offset,
        }


class DocumentRepository:
    """Read document metadata produced by ingest-worker."""

    async def list_documents(self, db: AsyncSession, filters: DocumentFilters) -> tuple[list[dict], int]:
        params = filters.params()
        rows_result = await db.execute(
            text(
                f"""
                SELECT
                    document_id,
                    document_title,
                    source_type,
                    data_source_type,
                    access_scope,
                    chunk_count,
                    status,
                    indexed_at,
                    updated_at
                FROM ingest.documents d
                WHERE tenant_id = CAST(:tenant_id AS varchar)
                  AND (
                    is_conversation = FALSE
                    OR EXISTS (
                        SELECT 1
                        FROM public.chat_sessions cs
                        WHERE cs.id = d.conversation_id
                          AND cs.tenant_id = CAST(:tenant_id AS varchar)
                          AND cs.admin_id = CAST(:conversation_admin_id AS varchar)
                    )
                  )
                  AND (
                    CAST(:q AS varchar) IS NULL
                    OR normalize(document_title, NFC) ILIKE :q_like
                    OR source_path ILIKE :q_like
                  )
                  AND (CAST(:status AS varchar) IS NULL OR status = CAST(:status AS varchar))
                  AND (CAST(:status AS varchar) IS NOT NULL OR status IS DISTINCT FROM 'deleted')
                  AND (
                    CAST(:data_source_type AS varchar) IS NOT NULL
                    OR CAST(:is_conversation AS boolean) IS NOT NULL
                    OR CAST(:conversation_id AS uuid) IS NOT NULL
                    OR data_source_type IS DISTINCT FROM CAST(:excluded_default_data_source_type AS varchar)
                  )
                  AND (
                    CAST(:data_source_type AS varchar) IS NULL
                    OR data_source_type = CAST(:data_source_type AS varchar)
                  )
                  AND (
                    CAST(:filter AS varchar) IS NULL
                    OR (CAST(:filter AS varchar) = 'nl2sql' AND data_source_type = 'nl2sql')
                    OR (CAST(:filter AS varchar) = 'datamart' AND data_source_type = 'datamart')
                    OR (
                        CAST(:filter AS varchar) = 'rag'
                        AND data_source_type IS DISTINCT FROM 'nl2sql'
                        AND data_source_type IS DISTINCT FROM 'datamart'
                    )
                  )
                  AND (CAST(:access_scope AS varchar) IS NULL OR access_scope = CAST(:access_scope AS varchar))
                  AND (
                    CAST(:is_conversation AS boolean) IS NULL
                    OR is_conversation = CAST(:is_conversation AS boolean)
                  )
                  AND (
                    CAST(:conversation_id AS uuid) IS NULL
                    OR conversation_id = CAST(:conversation_id AS uuid)
                  )
                  AND (
                    CAST(:organization_code AS varchar) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = CAST(:organization_code AS varchar)
                  )
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = ANY(CAST(:allowed_organization_codes AS varchar[]))
                  )
                ORDER BY updated_at DESC NULLS LAST, indexed_at DESC NULLS LAST
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        count_result = await db.execute(
            text(
                f"""
                SELECT COUNT(*) AS total
                FROM ingest.documents d
                WHERE tenant_id = CAST(:tenant_id AS varchar)
                  AND (
                    is_conversation = FALSE
                    OR EXISTS (
                        SELECT 1
                        FROM public.chat_sessions cs
                        WHERE cs.id = d.conversation_id
                          AND cs.tenant_id = CAST(:tenant_id AS varchar)
                          AND cs.admin_id = CAST(:conversation_admin_id AS varchar)
                    )
                  )
                  AND (
                    CAST(:q AS varchar) IS NULL
                    OR normalize(document_title, NFC) ILIKE :q_like
                    OR source_path ILIKE :q_like
                  )
                  AND (CAST(:status AS varchar) IS NULL OR status = CAST(:status AS varchar))
                  AND (CAST(:status AS varchar) IS NOT NULL OR status IS DISTINCT FROM 'deleted')
                  AND (
                    CAST(:data_source_type AS varchar) IS NOT NULL
                    OR CAST(:is_conversation AS boolean) IS NOT NULL
                    OR CAST(:conversation_id AS uuid) IS NOT NULL
                    OR data_source_type IS DISTINCT FROM CAST(:excluded_default_data_source_type AS varchar)
                  )
                  AND (
                    CAST(:data_source_type AS varchar) IS NULL
                    OR data_source_type = CAST(:data_source_type AS varchar)
                  )
                  AND (
                    CAST(:filter AS varchar) IS NULL
                    OR (CAST(:filter AS varchar) = 'nl2sql' AND data_source_type = 'nl2sql')
                    OR (CAST(:filter AS varchar) = 'datamart' AND data_source_type = 'datamart')
                    OR (
                        CAST(:filter AS varchar) = 'rag'
                        AND data_source_type IS DISTINCT FROM 'nl2sql'
                        AND data_source_type IS DISTINCT FROM 'datamart'
                    )
                  )
                  AND (CAST(:access_scope AS varchar) IS NULL OR access_scope = CAST(:access_scope AS varchar))
                  AND (
                    CAST(:is_conversation AS boolean) IS NULL
                    OR is_conversation = CAST(:is_conversation AS boolean)
                  )
                  AND (
                    CAST(:conversation_id AS uuid) IS NULL
                    OR conversation_id = CAST(:conversation_id AS uuid)
                  )
                  AND (
                    CAST(:organization_code AS varchar) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = CAST(:organization_code AS varchar)
                  )
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = ANY(CAST(:allowed_organization_codes AS varchar[]))
                  )
                """
            ),
            params,
        )
        return [dict(row) for row in rows_result.mappings().all()], int(count_result.scalar_one() or 0)

    async def get_document(self, db: AsyncSession, document_id: UUID) -> dict | None:
        result = await db.execute(
            text(
                f"""
                SELECT
                    document_id,
                    document_title,
                    source_path,
                    source_type,
                    checksum,
                    parser,
                    access_scope,
                    is_conversation,
                    conversation_id,
                    data_source_type,
                    object_key,
                    {_TENANT_ID_EXPR} AS tenant_id,
                    {_ORGANIZATION_CODE_EXPR} AS organization_code,
                    data_source_id,
                    parser_metadata,
                    chunk_count,
                    status,
                    indexed_at,
                    updated_at,
                    column_list,
                    description
                FROM ingest.documents
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                """
            ),
            {"document_id": document_id, "tenant_id": settings.tenant_id},
        )
        row = result.mappings().first()
        return dict(row) if row else None

    async def is_conversation_owned_by_admin(
        self,
        db: AsyncSession,
        conversation_id: UUID,
        *,
        admin_id: str,
    ) -> bool:
        result = await db.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM public.chat_sessions
                    WHERE id = :conversation_id
                      AND tenant_id = CAST(:tenant_id AS varchar)
                      AND admin_id = CAST(:admin_id AS varchar)
                )
                """
            ),
            {
                "conversation_id": conversation_id,
                "tenant_id": settings.tenant_id,
                "admin_id": admin_id,
            },
        )
        return bool(result.scalar_one())

    async def list_document_versions(self, db: AsyncSession, document_id: UUID) -> list[dict]:
        result = await db.execute(
            text(
                """
                WITH anchor AS (
                    SELECT
                        COALESCE(NULLIF(source_path, ''), NULLIF(document_title, ''), document_id::text)
                            AS version_group_key,
                        is_conversation,
                        conversation_id
                    FROM ingest.documents
                    WHERE document_id = :document_id
                      AND tenant_id = CAST(:tenant_id AS varchar)
                )
                SELECT
                    d.document_id AS version_id,
                    d.document_title,
                    d.source_path,
                    d.source_type,
                    d.checksum,
                    d.object_key,
                    d.data_source_id,
                    d.tenant_id,
                    d.organization_code,
                    d.chunk_count,
                    d.status,
                    d.indexed_at,
                    d.updated_at,
                    d.parser_metadata
                FROM ingest.documents d
                JOIN anchor a
                  ON COALESCE(NULLIF(d.source_path, ''), NULLIF(d.document_title, ''), d.document_id::text)
                     = a.version_group_key
                WHERE d.tenant_id = CAST(:tenant_id AS varchar)
                  AND d.is_conversation = a.is_conversation
                  AND (
                    a.is_conversation = FALSE
                    OR d.conversation_id = a.conversation_id
                  )
                ORDER BY d.indexed_at DESC NULLS LAST, d.updated_at DESC NULLS LAST
                """
            ),
            {"document_id": document_id, "tenant_id": settings.tenant_id},
        )
        return [dict(row) for row in result.mappings().all()]

    async def list_chunks(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[dict], int]:
        limit = max(1, min(page_size, 100))
        offset = (max(page, 1) - 1) * limit
        params = {
            "document_id": document_id,
            "tenant_id": settings.tenant_id,
            "limit": limit,
            "offset": offset,
        }
        rows_result = await db.execute(
            text(
                """
                SELECT
                    c.chunk_id,
                    c.document_id,
                    c.chunk_index,
                    c.content,
                    c.section_title,
                    c.page_numbers,
                    c.is_table,
                    c.keywords,
                    c.access_scope,
                    c.is_conversation,
                    c.conversation_id,
                    c.created_at
                FROM ingest.chunks c
                JOIN ingest.documents d
                  ON d.document_id = c.document_id
                 AND d.tenant_id = CAST(:tenant_id AS varchar)
                WHERE c.document_id = :document_id
                  AND c.tenant_id = CAST(:tenant_id AS varchar)
                ORDER BY c.chunk_index ASC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
        count_result = await db.execute(
            text(
                """
                SELECT COUNT(*) AS total
                FROM ingest.chunks c
                JOIN ingest.documents d
                  ON d.document_id = c.document_id
                 AND d.tenant_id = CAST(:tenant_id AS varchar)
                WHERE c.document_id = :document_id
                  AND c.tenant_id = CAST(:tenant_id AS varchar)
                """
            ),
            {"document_id": document_id, "tenant_id": settings.tenant_id},
        )
        return [dict(row) for row in rows_result.mappings().all()], int(count_result.scalar_one() or 0)

    async def get_stats(self, db: AsyncSession, filters: DocumentFilters | None = None) -> dict:
        params = (filters or DocumentFilters()).params()
        overview_result = await db.execute(
            text(
                f"""
                SELECT
                    COUNT(*) AS total_documents,
                    COALESCE(SUM(chunk_count), 0) AS total_chunks,
                    COUNT(*) FILTER (WHERE status = 'indexed') AS indexed_documents,
                    COUNT(*) FILTER (WHERE status = 'failed') AS failed_documents,
                    MAX(updated_at) AS last_updated_at
                FROM ingest.documents
                WHERE tenant_id = CAST(:tenant_id AS varchar)
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = ANY(CAST(:allowed_organization_codes AS varchar[]))
                )
                  AND status IS DISTINCT FROM 'deleted'
                  AND (
                    CAST(:data_source_type AS varchar) IS NOT NULL
                    OR data_source_type IS DISTINCT FROM CAST(:excluded_default_data_source_type AS varchar)
                  )
                """
            ),
            params,
        )
        status_result = await db.execute(
            text(
                f"""
                SELECT status, COUNT(*) AS count
                FROM ingest.documents
                WHERE tenant_id = CAST(:tenant_id AS varchar)
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = ANY(CAST(:allowed_organization_codes AS varchar[]))
                )
                  AND status IS DISTINCT FROM 'deleted'
                  AND (
                    CAST(:data_source_type AS varchar) IS NOT NULL
                    OR data_source_type IS DISTINCT FROM CAST(:excluded_default_data_source_type AS varchar)
                  )
                GROUP BY status
                ORDER BY count DESC, status ASC
                """
            ),
            params,
        )
        source_result = await db.execute(
            text(
                f"""
                SELECT data_source_type, COUNT(*) AS count
                FROM ingest.documents
                WHERE tenant_id = CAST(:tenant_id AS varchar)
                  AND (
                    CAST(:allowed_organization_codes AS varchar[]) IS NULL
                    OR {_ORGANIZATION_CODE_EXPR} = ANY(CAST(:allowed_organization_codes AS varchar[]))
                )
                  AND status IS DISTINCT FROM 'deleted'
                  AND (
                    CAST(:data_source_type AS varchar) IS NOT NULL
                    OR data_source_type IS DISTINCT FROM CAST(:excluded_default_data_source_type AS varchar)
                  )
                GROUP BY data_source_type
                ORDER BY count DESC, data_source_type ASC
                """
            ),
            params,
        )
        overview = dict(overview_result.mappings().one())
        overview["by_status"] = [dict(row) for row in status_result.mappings().all()]
        overview["by_data_source_type"] = [dict(row) for row in source_result.mappings().all()]
        return overview

    async def update_document_status(self, db: AsyncSession, document_id: UUID, *, status: str) -> None:
        await db.execute(
            text(
                """
                UPDATE ingest.documents
                SET status = :status, updated_at = NOW()
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                """
            ),
            {"document_id": document_id, "status": status, "tenant_id": settings.tenant_id},
        )

    async def update_document_metadata(self, db: AsyncSession, document_id: UUID, updates: dict) -> None:
        await db.execute(
            text(
                """
                UPDATE ingest.documents
                SET
                    document_title = COALESCE(:document_title, document_title),
                    data_source_type = CASE
                        WHEN :data_source_type_is_set THEN CAST(:data_source_type AS varchar)
                        ELSE data_source_type
                    END,
                    description = CASE
                        WHEN :description_is_set THEN CAST(:description AS varchar)
                        ELSE description
                    END,
                    column_list = CASE
                        WHEN :column_list_is_set THEN CAST(:column_list AS varchar)
                        ELSE column_list
                    END,
                    parser_metadata = COALESCE(parser_metadata, '{}'::jsonb) || CAST(:parser_metadata_patch AS JSONB),
                    updated_at = NOW()
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                """
            ),
            {
                "document_id": document_id,
                "tenant_id": settings.tenant_id,
                "document_title": updates.get("document_title"),
                "data_source_type": updates.get("data_source_type"),
                "data_source_type_is_set": "data_source_type" in updates,
                "description": updates.get("description"),
                "description_is_set": "description" in updates,
                "column_list": updates.get("column_list"),
                "column_list_is_set": "column_list" in updates,
                "parser_metadata_patch": json.dumps(self._admin_metadata_patch(updates), ensure_ascii=False),
            },
        )

    async def update_document_access_scope(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        access_scope: str,
    ) -> None:
        await db.execute(
            text(
                """
                UPDATE ingest.documents
                SET access_scope = CAST(:access_scope AS varchar), updated_at = NOW()
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                """
            ),
            {
                "document_id": document_id,
                "access_scope": access_scope,
                "tenant_id": settings.tenant_id,
            },
        )
        await db.execute(
            text(
                """
                UPDATE ingest.chunks
                SET access_scope = CAST(:access_scope AS varchar)
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                  AND EXISTS (
                    SELECT 1
                    FROM ingest.documents d
                    WHERE d.document_id = :document_id
                      AND d.tenant_id = CAST(:tenant_id AS varchar)
                  )
                """
            ),
            {
                "document_id": document_id,
                "access_scope": access_scope,
                "tenant_id": settings.tenant_id,
            },
        )

    @staticmethod
    def _admin_metadata_patch(updates: dict) -> dict:
        patch = {}
        if updates.get("document_title") is not None:
            patch["admin_document_title"] = updates["document_title"]
        if "data_source_type" in updates:
            patch["admin_data_source_type"] = updates["data_source_type"]
        return patch

    async def delete_document_chunks(self, db: AsyncSession, document_id: UUID) -> int:
        result = await db.execute(
            text(
                """
                DELETE FROM ingest.chunks
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                  AND EXISTS (
                    SELECT 1
                    FROM ingest.documents d
                    WHERE d.document_id = :document_id
                      AND d.tenant_id = CAST(:tenant_id AS varchar)
                  )
                """
            ),
            {"document_id": document_id, "tenant_id": settings.tenant_id},
        )
        return int(result.rowcount or 0)

    async def create_datamart_document(
        self,
        db: AsyncSession,
        *,
        document_id: UUID,
        document_title: str,
        table_name: str,
        column_list: str,
        description: str | None,
        access_scope: str,
        organization_code: str | None,
        source_path: str,
    ) -> bool:
        """Insert the metadata row for a datamart table. False when it is already registered.

        There is no unique constraint to lean on (the table layout is unchanged),
        so the duplicate check and the insert run under one advisory lock that
        is held until the request's transaction commits. Two admins registering
        the same table at once therefore cannot both pass the check.

        ``table_name`` holds the datamart's own table; it is never one of ours.
        ``object_key`` and ``checksum`` stay NULL because there is no file.
        """
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(CAST(:lock_key AS text), 0))"),
            {"lock_key": f"datamart:{settings.tenant_id}:{table_name}"},
        )
        existing = await db.execute(
            text(
                """
                SELECT 1
                FROM ingest.documents
                WHERE tenant_id = CAST(:tenant_id AS varchar)
                  AND data_source_type = 'datamart'
                  AND table_name = CAST(:table_name AS text)
                LIMIT 1
                """
            ),
            {"tenant_id": settings.tenant_id, "table_name": table_name},
        )
        if existing.first() is not None:
            return False

        await db.execute(
            text(
                """
                INSERT INTO ingest.documents (
                    document_id, document_title, source_type, data_source_type,
                    table_name, column_list, description,
                    access_scope, tenant_id, organization_code, source_path
                ) VALUES (
                    CAST(:document_id AS uuid), :document_title, 'datamart', 'datamart',
                    :table_name, :column_list, :description,
                    :access_scope, :tenant_id, :organization_code, :source_path
                )
                """
            ),
            {
                "document_id": document_id,
                "document_title": document_title,
                "table_name": table_name,
                "column_list": column_list,
                "description": description,
                "access_scope": access_scope,
                "tenant_id": settings.tenant_id,
                "organization_code": organization_code,
                "source_path": source_path,
            },
        )
        return True

    async def delete_datamart_document(self, db: AsyncSession, document_id: UUID) -> dict | None:
        """Remove a datamart document's metadata row. Nothing else.

        A datamart row only points at a table that lives in the external
        datamart; there is no table of ours behind it, so unlike the NL2SQL
        dataset delete this has no DROP and touches no other system. The
        data_source_type condition keeps it from ever deleting another kind
        of row. Returns the deleted row's table_name (None when the row had
        none), or None when no datamart row matched.
        """
        result = await db.execute(
            text(
                """
                DELETE FROM ingest.documents
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                  AND data_source_type = 'datamart'
                RETURNING table_name
                """
            ),
            {"document_id": document_id, "tenant_id": settings.tenant_id},
        )
        row = result.mappings().first()
        return None if row is None else {"table_name": row["table_name"]}

    async def create_document_action(
        self,
        db: AsyncSession,
        *,
        document_id: UUID,
        action_type: str,
        status: str,
        requested_by: str | None = None,
        job_id: str | None = None,
        reason: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        result = await db.execute(
            text(
                """
                INSERT INTO admin.document_actions (
                    document_id,
                    action_type,
                    status,
                    requested_by,
                    job_id,
                    reason,
                    metadata,
                    completed_at
                ) VALUES (
                    :document_id,
                    CAST(:action_type AS varchar),
                    CAST(:status AS varchar),
                    CAST(:requested_by AS varchar),
                    CAST(:job_id AS varchar),
                    :reason,
                    CAST(:metadata AS JSONB),
                    CASE WHEN CAST(:status AS varchar) IN ('completed', 'failed') THEN NOW() ELSE NULL END
                )
                RETURNING
                    id,
                    document_id,
                    action_type,
                    status,
                    requested_by,
                    job_id,
                    reason,
                    metadata,
                    completed_at,
                    created_at,
                    updated_at
                """
            ),
            {
                "document_id": document_id,
                "action_type": action_type,
                "status": status,
                "requested_by": requested_by,
                "job_id": job_id,
                "reason": reason,
                "metadata": json.dumps(metadata or {}, ensure_ascii=False),
            },
        )
        return dict(result.mappings().one())
