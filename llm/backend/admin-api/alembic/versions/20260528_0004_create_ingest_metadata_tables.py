"""create ingest metadata tables

Revision ID: 20260528_0004
Revises: 20260528_0003
Create Date: 2026-05-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20260528_0004"
down_revision = "20260528_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS ingest")

    op.create_table(
        "documents",
        sa.Column("document_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_title", sa.Text(), nullable=False),
        sa.Column("source_path", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(length=80), nullable=True),
        sa.Column("checksum", sa.String(length=128), nullable=True),
        sa.Column("parser", sa.String(length=80), nullable=True),
        sa.Column("department", sa.String(length=200), nullable=True),
        sa.Column("business_name", sa.String(length=300), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("document_type", sa.String(length=120), nullable=True),
        sa.Column("access_scope", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'::text[]")),
        sa.Column("data_source_type", sa.String(length=80), nullable=True),
        sa.Column("published_date", sa.Date(), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("version", sa.String(length=80), nullable=True),
        sa.Column("business_domain", sa.String(length=200), nullable=True),
        sa.Column("object_key", sa.Text(), nullable=True),
        sa.Column("parser_metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="indexed"),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="ingest",
    )
    op.create_index("ix_ingest_documents_checksum", "documents", ["checksum"], schema="ingest")
    op.create_index("ix_ingest_documents_status", "documents", ["status"], schema="ingest")
    op.create_index("ix_ingest_documents_department", "documents", ["department"], schema="ingest")
    op.create_index("ix_ingest_documents_document_type", "documents", ["document_type"], schema="ingest")
    op.create_index("ix_ingest_documents_data_source_type", "documents", ["data_source_type"], schema="ingest")
    op.create_index("ix_ingest_documents_year", "documents", ["year"], schema="ingest")
    op.create_index("ix_ingest_documents_updated_at", "documents", ["updated_at"], schema="ingest")

    op.create_table(
        "chunks",
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("section_title", sa.Text(), nullable=True),
        sa.Column("page_numbers", postgresql.ARRAY(sa.Integer()), nullable=False, server_default=sa.text("'{}'::integer[]")),
        sa.Column("is_table", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("keywords", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'::text[]")),
        sa.Column("access_scope", postgresql.ARRAY(sa.Text()), nullable=False, server_default=sa.text("'{}'::text[]")),
        sa.Column("chunk_strategy", sa.String(length=80), nullable=True),
        sa.Column("chunk_strategy_version", sa.String(length=40), nullable=True),
        sa.Column("semantic_threshold", sa.Float(), nullable=True),
        sa.Column("applied_strategy", sa.String(length=80), nullable=True),
        sa.Column("fallback_reason", sa.Text(), nullable=True),
        sa.Column("fallback_collection", sa.String(length=120), nullable=True),
        sa.Column("target_collection", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["document_id"], ["ingest.documents.document_id"], ondelete="CASCADE"),
        schema="ingest",
    )
    op.create_index("ix_ingest_chunks_document_id", "chunks", ["document_id"], schema="ingest")
    op.create_index("ix_ingest_chunks_document_index", "chunks", ["document_id", "chunk_index"], schema="ingest")


def downgrade() -> None:
    op.drop_index("ix_ingest_chunks_document_index", table_name="chunks", schema="ingest")
    op.drop_index("ix_ingest_chunks_document_id", table_name="chunks", schema="ingest")
    op.drop_table("chunks", schema="ingest")

    op.drop_index("ix_ingest_documents_updated_at", table_name="documents", schema="ingest")
    op.drop_index("ix_ingest_documents_year", table_name="documents", schema="ingest")
    op.drop_index("ix_ingest_documents_data_source_type", table_name="documents", schema="ingest")
    op.drop_index("ix_ingest_documents_document_type", table_name="documents", schema="ingest")
    op.drop_index("ix_ingest_documents_department", table_name="documents", schema="ingest")
    op.drop_index("ix_ingest_documents_status", table_name="documents", schema="ingest")
    op.drop_index("ix_ingest_documents_checksum", table_name="documents", schema="ingest")
    op.drop_table("documents", schema="ingest")
