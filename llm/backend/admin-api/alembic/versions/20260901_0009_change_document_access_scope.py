"""change document access scope and add conversation linkage

Revision ID: 20260901_0009
Revises: 20260901_0008
Create Date: 2026-09-01
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20260901_0009"
down_revision = "20260901_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Legacy role arrays and conversation UUID arrays cannot be mapped to
    # open/close without changing their meaning. Data deletion and reingestion
    # are a separate, coordinated cutover step, so this migration must fail
    # instead of silently converting or deleting existing documents.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM ingest.documents LIMIT 1)
               OR EXISTS (SELECT 1 FROM ingest.chunks LIMIT 1) THEN
                RAISE EXCEPTION
                    'ingest document data must be deleted before applying revision 20260901_0009';
            END IF;
        END
        $$;
        """
    )

    for table_name in ("documents", "chunks"):
        op.alter_column(
            table_name,
            "access_scope",
            schema="ingest",
            existing_type=postgresql.ARRAY(sa.Text()),
            server_default=None,
        )
        op.alter_column(
            table_name,
            "access_scope",
            schema="ingest",
            existing_type=postgresql.ARRAY(sa.Text()),
            type_=sa.String(length=10),
            existing_nullable=False,
            postgresql_using="'close'::varchar(10)",
        )
        op.alter_column(
            table_name,
            "access_scope",
            schema="ingest",
            existing_type=sa.String(length=10),
            existing_nullable=False,
            server_default=sa.text("'close'"),
        )
        op.add_column(
            table_name,
            sa.Column(
                "is_conversation",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            schema="ingest",
        )
        op.add_column(
            table_name,
            sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
            schema="ingest",
        )
        op.create_check_constraint(
            f"ck_ingest_{table_name}_access_scope",
            table_name,
            "access_scope IN ('open', 'close')",
            schema="ingest",
        )
        op.create_check_constraint(
            f"ck_ingest_{table_name}_conversation_link",
            table_name,
            """
            (is_conversation = TRUE AND conversation_id IS NOT NULL)
            OR
            (is_conversation = FALSE AND conversation_id IS NULL)
            """,
            schema="ingest",
        )

    op.create_index(
        "idx_documents_scope_conversation",
        "documents",
        ["access_scope", "is_conversation"],
        schema="ingest",
    )
    op.create_index(
        "idx_documents_conversation_id",
        "documents",
        ["conversation_id"],
        schema="ingest",
        postgresql_where=sa.text("is_conversation = TRUE"),
    )


def downgrade() -> None:
    # A legacy schema cannot represent conversation linkage. Refuse to discard
    # that association silently; callers must remove reingestable conversation
    # documents before downgrading.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM ingest.documents WHERE is_conversation = TRUE LIMIT 1
            ) OR EXISTS (
                SELECT 1 FROM ingest.chunks WHERE is_conversation = TRUE LIMIT 1
            ) THEN
                RAISE EXCEPTION
                    'conversation document data must be deleted before downgrading revision 20260901_0009';
            END IF;
        END
        $$;
        """
    )

    op.drop_index("idx_documents_conversation_id", table_name="documents", schema="ingest")
    op.drop_index("idx_documents_scope_conversation", table_name="documents", schema="ingest")

    for table_name in ("chunks", "documents"):
        op.drop_constraint(
            f"ck_ingest_{table_name}_conversation_link",
            table_name,
            schema="ingest",
            type_="check",
        )
        op.drop_constraint(
            f"ck_ingest_{table_name}_access_scope",
            table_name,
            schema="ingest",
            type_="check",
        )
        op.drop_column(table_name, "conversation_id", schema="ingest")
        op.drop_column(table_name, "is_conversation", schema="ingest")
        op.alter_column(
            table_name,
            "access_scope",
            schema="ingest",
            existing_type=sa.String(length=10),
            server_default=None,
        )
        op.alter_column(
            table_name,
            "access_scope",
            schema="ingest",
            existing_type=sa.String(length=10),
            type_=postgresql.ARRAY(sa.Text()),
            existing_nullable=False,
            postgresql_using="""
                CASE access_scope
                    WHEN 'open' THEN ARRAY['citizen', 'jc_admin', 'cb_admin']::text[]
                    ELSE ARRAY['jc_admin', 'cb_admin']::text[]
                END
            """,
        )
        op.alter_column(
            table_name,
            "access_scope",
            schema="ingest",
            existing_type=postgresql.ARRAY(sa.Text()),
            existing_nullable=False,
            server_default=sa.text("'{}'::text[]"),
        )
