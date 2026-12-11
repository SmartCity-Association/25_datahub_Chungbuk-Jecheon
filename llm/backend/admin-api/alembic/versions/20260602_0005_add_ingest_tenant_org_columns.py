"""add explicit tenant and organization columns to ingest metadata

Revision ID: 20260602_0005
Revises: 20260528_0004
Create Date: 2026-06-02
"""

from __future__ import annotations

from alembic import op

revision = "20260602_0005"
down_revision = "20260528_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE ingest.documents ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(80)")
    op.execute("ALTER TABLE ingest.documents ADD COLUMN IF NOT EXISTS organization_code VARCHAR(80)")
    op.execute("ALTER TABLE ingest.chunks ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(80)")
    op.execute("ALTER TABLE ingest.chunks ADD COLUMN IF NOT EXISTS organization_code VARCHAR(80)")

    op.execute(
        """
        UPDATE ingest.documents
        SET
            organization_code = COALESCE(
                NULLIF(parser_metadata->>'organization_code', ''),
                CASE
                    WHEN region = '충청북도' THEN 'chungbuk'
                    WHEN region = '제천시' THEN 'jecheon'
                    ELSE NULL
                END
            ),
            tenant_id = COALESCE(
                NULLIF(parser_metadata->>'tenant_id', ''),
                CASE
                    WHEN COALESCE(NULLIF(parser_metadata->>'organization_code', ''), region) IN ('chungbuk', '충청북도')
                        THEN 'chungbuk-do'
                    WHEN COALESCE(NULLIF(parser_metadata->>'organization_code', ''), region) IN ('jecheon', '제천시')
                        THEN 'jecheon-si'
                    ELSE NULL
                END
            )
        WHERE tenant_id IS NULL OR organization_code IS NULL
        """
    )
    op.execute(
        """
        UPDATE ingest.chunks c
        SET
            tenant_id = d.tenant_id,
            organization_code = d.organization_code
        FROM ingest.documents d
        WHERE c.document_id = d.document_id
          AND (c.tenant_id IS NULL OR c.organization_code IS NULL)
        """
    )

    op.execute("CREATE INDEX IF NOT EXISTS ix_ingest_documents_tenant_id ON ingest.documents (tenant_id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ingest_documents_organization_code "
        "ON ingest.documents (organization_code)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_ingest_chunks_tenant_id ON ingest.chunks (tenant_id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ingest_chunks_organization_code "
        "ON ingest.chunks (organization_code)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ingest.ix_ingest_chunks_organization_code")
    op.execute("DROP INDEX IF EXISTS ingest.ix_ingest_chunks_tenant_id")
    op.execute("DROP INDEX IF EXISTS ingest.ix_ingest_documents_organization_code")
    op.execute("DROP INDEX IF EXISTS ingest.ix_ingest_documents_tenant_id")
    op.execute("ALTER TABLE ingest.chunks DROP COLUMN IF EXISTS organization_code")
    op.execute("ALTER TABLE ingest.chunks DROP COLUMN IF EXISTS tenant_id")
    op.execute("ALTER TABLE ingest.documents DROP COLUMN IF EXISTS organization_code")
    op.execute("ALTER TABLE ingest.documents DROP COLUMN IF EXISTS tenant_id")
