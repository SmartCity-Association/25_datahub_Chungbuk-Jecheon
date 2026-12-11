"""add datasource link to ingest metadata

Revision ID: 20260602_0006
Revises: 20260602_0005
Create Date: 2026-06-02
"""

from __future__ import annotations

from alembic import op

revision = "20260602_0006"
down_revision = "20260602_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE ingest.documents ADD COLUMN IF NOT EXISTS data_source_id UUID")
    op.execute("ALTER TABLE ingest.chunks ADD COLUMN IF NOT EXISTS data_source_id UUID")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ingest_documents_data_source_id ON ingest.documents (data_source_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ingest_chunks_data_source_id ON ingest.chunks (data_source_id)")
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'fk_ingest_documents_data_source_id'
                  AND connamespace = 'ingest'::regnamespace
            ) THEN
                ALTER TABLE ingest.documents
                ADD CONSTRAINT fk_ingest_documents_data_source_id
                FOREIGN KEY (data_source_id)
                REFERENCES admin.data_sources(id)
                ON DELETE SET NULL;
            END IF;
        END $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'fk_ingest_chunks_data_source_id'
                  AND connamespace = 'ingest'::regnamespace
            ) THEN
                ALTER TABLE ingest.chunks
                ADD CONSTRAINT fk_ingest_chunks_data_source_id
                FOREIGN KEY (data_source_id)
                REFERENCES admin.data_sources(id)
                ON DELETE SET NULL;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE ingest.chunks DROP CONSTRAINT IF EXISTS fk_ingest_chunks_data_source_id")
    op.execute("ALTER TABLE ingest.documents DROP CONSTRAINT IF EXISTS fk_ingest_documents_data_source_id")
    op.execute("DROP INDEX IF EXISTS ingest.ix_ingest_chunks_data_source_id")
    op.execute("DROP INDEX IF EXISTS ingest.ix_ingest_documents_data_source_id")
    op.execute("ALTER TABLE ingest.chunks DROP COLUMN IF EXISTS data_source_id")
    op.execute("ALTER TABLE ingest.documents DROP COLUMN IF EXISTS data_source_id")
