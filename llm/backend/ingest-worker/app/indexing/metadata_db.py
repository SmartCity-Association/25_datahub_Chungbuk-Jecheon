"""PostgreSQL metadata persistence for indexed documents and chunks.

Stores document/chunk metadata in the ``ingest`` schema so the admin
dashboard can query knowledge-base status and the online pipeline can
look up source documents for citation links.
"""

from __future__ import annotations

import json

import sqlalchemy as sa

from app.config import settings
from app.models.chunks import ChunkRecord
from app.models.metadata import DocumentMetadata
from app.models.pipeline_result import PipelineResult
from app.models.retired_metadata import clean_parser_metadata

_DOCUMENTS_TABLE = "ingest.documents"
_CHUNKS_TABLE = "ingest.chunks"


def get_engine() -> sa.Engine:
    return sa.create_engine(settings.database_url, pool_pre_ping=True)


def _strip_nul(value):
    """Remove NUL (0x00) characters that Postgres/psycopg2 reject in text params.

    PDF text extraction (e.g. PyMuPDF) can yield NUL bytes embedded in
    otherwise valid strings; psycopg2 raises ``ValueError: A string literal
    cannot contain NUL (0x00) characters`` if they reach ``executemany``.
    """
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [_strip_nul(v) for v in value]
    if isinstance(value, dict):
        return {k: _strip_nul(v) for k, v in value.items()}
    return value


def save_pipeline_result(result: PipelineResult) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        _ensure_observability_columns(conn)
        _upsert_document(conn, result.metadata, chunk_count=len(result.chunks))
        _delete_existing_chunks(conn, result.metadata.document_id)
        _insert_chunks(conn, result.chunks)


def get_user_document_for_delete(
    *,
    document_id: str,
    conversation_id: str,
    user_id: str | None,
) -> dict | None:
    engine = get_engine()
    with engine.connect() as conn:
        row = (
            conn.execute(
                sa.text(f"""
                SELECT
                    document_id,
                    document_title,
                    object_key,
                    status,
                    parser_metadata
                FROM {_DOCUMENTS_TABLE}
                WHERE document_id = :document_id
                  AND data_source_type = 'chat_upload'
                  AND status IS DISTINCT FROM 'deleted'
                  AND is_conversation IS TRUE
                  AND conversation_id = CAST(:conversation_id AS UUID)
                  AND (
                    CAST(:user_id AS text) IS NULL
                    OR COALESCE(
                        COALESCE(parser_metadata, '{{}}'::jsonb)->>'user_id',
                        CAST(:user_id AS text)
                    ) = CAST(:user_id AS text)
                  )
                LIMIT 1
            """),
                {
                    "document_id": document_id,
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                },
            )
            .mappings()
            .first()
        )
    return dict(row) if row is not None else None


def list_user_documents_for_delete(
    *,
    conversation_id: str,
    user_id: str,
) -> list[dict]:
    engine = get_engine()
    with engine.connect() as conn:
        rows = (
            conn.execute(
                sa.text(f"""
                SELECT
                    document_id,
                    document_title,
                    object_key,
                    status,
                    parser_metadata
                FROM {_DOCUMENTS_TABLE}
                WHERE data_source_type = 'chat_upload'
                  AND status IS DISTINCT FROM 'deleted'
                  AND is_conversation IS TRUE
                  AND conversation_id = CAST(:conversation_id AS UUID)
                  AND COALESCE(
                    COALESCE(parser_metadata, '{{}}'::jsonb)->>'user_id',
                    CAST(:user_id AS text)
                  ) = CAST(:user_id AS text)
                ORDER BY updated_at ASC, document_id ASC
            """),
                {
                    "conversation_id": conversation_id,
                    "user_id": user_id,
                },
            )
            .mappings()
            .all()
        )
    return [dict(row) for row in rows]


def delete_chunks_and_mark_document_deleted(document_id: str) -> int:
    engine = get_engine()
    with engine.begin() as conn:
        result = conn.execute(
            sa.text(f"DELETE FROM {_CHUNKS_TABLE} WHERE document_id = :document_id"),
            {"document_id": document_id},
        )
        conn.execute(
            sa.text(f"""
                UPDATE {_DOCUMENTS_TABLE}
                SET status = 'deleted', updated_at = NOW()
                WHERE document_id = :document_id
            """),
            {"document_id": document_id},
        )
    return int(getattr(result, "rowcount", 0) or 0)


def _ensure_observability_columns(conn: sa.Connection) -> None:
    conn.execute(
        sa.text(f"""
            ALTER TABLE {_DOCUMENTS_TABLE}
            ADD COLUMN IF NOT EXISTS parser_metadata JSONB DEFAULT '{{}}'::jsonb,
            ADD COLUMN IF NOT EXISTS tenant_id TEXT,
            ADD COLUMN IF NOT EXISTS organization_code TEXT,
            ADD COLUMN IF NOT EXISTS data_source_id UUID
        """)
    )
    conn.execute(
        sa.text(f"""
            ALTER TABLE {_CHUNKS_TABLE}
            ADD COLUMN IF NOT EXISTS tenant_id TEXT,
            ADD COLUMN IF NOT EXISTS organization_code TEXT,
            ADD COLUMN IF NOT EXISTS data_source_id UUID,
            ADD COLUMN IF NOT EXISTS chunk_strategy TEXT,
            ADD COLUMN IF NOT EXISTS chunk_strategy_version TEXT,
            ADD COLUMN IF NOT EXISTS semantic_threshold DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS applied_strategy TEXT,
            ADD COLUMN IF NOT EXISTS fallback_reason TEXT,
            ADD COLUMN IF NOT EXISTS fallback_collection TEXT,
            ADD COLUMN IF NOT EXISTS target_collection TEXT
        """)
    )


def _upsert_document(conn: sa.Connection, meta: DocumentMetadata, *, chunk_count: int) -> None:
    data = {
        "document_id": meta.document_id,
        "document_title": meta.document_title,
        "source_path": meta.source_path,
        "source_type": meta.source_type,
        "checksum": meta.checksum,
        "parser": meta.parser,
        "tenant_id": meta.tenant_id,
        "organization_code": meta.organization_code,
        "data_source_id": meta.data_source_id,
        "access_scope": meta.access_scope,
        "is_conversation": meta.is_conversation,
        "conversation_id": meta.conversation_id,
        "data_source_type": meta.data_source_type,
        "object_key": meta.object_key,
        "parser_metadata": json.dumps(clean_parser_metadata(meta.parser_metadata), ensure_ascii=False),
        "chunk_count": chunk_count,
        "status": "indexed",
    }
    data = {k: _strip_nul(v) for k, v in data.items()}
    conn.execute(
        sa.text(f"""
            INSERT INTO {_DOCUMENTS_TABLE} (
                document_id, document_title, source_path, source_type, checksum,
                parser,
                tenant_id, organization_code, data_source_id, access_scope,
                is_conversation, conversation_id,
                data_source_type,
                object_key, parser_metadata, chunk_count, status
            ) VALUES (
                :document_id, :document_title, :source_path, :source_type, :checksum,
                :parser,
                :tenant_id, :organization_code, :data_source_id, :access_scope,
                :is_conversation, CAST(:conversation_id AS UUID),
                :data_source_type,
                :object_key, CAST(:parser_metadata AS JSONB),
                :chunk_count, :status
            )
            ON CONFLICT (document_id) DO UPDATE SET
                document_title = EXCLUDED.document_title,
                source_path = EXCLUDED.source_path,
                source_type = EXCLUDED.source_type,
                checksum = EXCLUDED.checksum,
                parser = EXCLUDED.parser,
                tenant_id = EXCLUDED.tenant_id,
                organization_code = EXCLUDED.organization_code,
                data_source_id = EXCLUDED.data_source_id,
                access_scope = EXCLUDED.access_scope,
                is_conversation = EXCLUDED.is_conversation,
                conversation_id = EXCLUDED.conversation_id,
                data_source_type = EXCLUDED.data_source_type,
                object_key = EXCLUDED.object_key,
                parser_metadata = EXCLUDED.parser_metadata,
                chunk_count = EXCLUDED.chunk_count,
                status = EXCLUDED.status,
                updated_at = NOW()
        """),
        data,
    )


def _delete_existing_chunks(conn: sa.Connection, document_id: str) -> None:
    conn.execute(
        sa.text(f"DELETE FROM {_CHUNKS_TABLE} WHERE document_id = :document_id"),
        {"document_id": document_id},
    )


def _insert_chunks(conn: sa.Connection, chunks: list[ChunkRecord]) -> None:
    if not chunks:
        return
    rows = []
    for chunk in chunks:
        rows.append(
            {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "section_title": chunk.section_title,
                "page_numbers": chunk.page_numbers,
                "is_table": chunk.is_table,
                "keywords": chunk.keywords,
                "access_scope": chunk.access_scope,
                "is_conversation": chunk.is_conversation,
                "conversation_id": chunk.conversation_id,
                "tenant_id": chunk.tenant_id,
                "organization_code": chunk.organization_code,
                "data_source_id": chunk.data_source_id,
                "chunk_strategy": chunk.chunk_strategy,
                "chunk_strategy_version": chunk.chunk_strategy_version,
                "semantic_threshold": chunk.semantic_threshold,
                "applied_strategy": chunk.applied_strategy,
                "fallback_reason": chunk.fallback_reason,
                "fallback_collection": chunk.fallback_collection,
                "target_collection": chunk.target_collection,
            }
        )
    rows = [{k: _strip_nul(v) for k, v in row.items()} for row in rows]
    conn.execute(
        sa.text(f"""
            INSERT INTO {_CHUNKS_TABLE} (
                chunk_id, document_id, chunk_index, content, section_title,
                page_numbers, is_table, keywords, access_scope,
                is_conversation, conversation_id,
                tenant_id, organization_code, data_source_id, chunk_strategy,
                chunk_strategy_version, semantic_threshold,
                applied_strategy, fallback_reason, fallback_collection,
                target_collection
            ) VALUES (
                :chunk_id, :document_id, :chunk_index, :content, :section_title,
                :page_numbers, :is_table, :keywords, :access_scope,
                :is_conversation, CAST(:conversation_id AS UUID),
                :tenant_id, :organization_code, :data_source_id, :chunk_strategy,
                :chunk_strategy_version, :semantic_threshold,
                :applied_strategy, :fallback_reason, :fallback_collection,
                :target_collection
            )
        """),
        rows,
    )


def document_exists_by_id(document_id: str) -> bool:
    engine = get_engine()
    with engine.connect() as conn:
        result = conn.execute(
            sa.text(f"SELECT 1 FROM {_DOCUMENTS_TABLE} WHERE document_id = CAST(:document_id AS UUID) LIMIT 1"),
            {"document_id": document_id},
        )
        return result.fetchone() is not None
