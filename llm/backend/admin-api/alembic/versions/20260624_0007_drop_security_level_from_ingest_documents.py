"""drop security_level from ingest documents

Revision ID: 20260624_0007
Revises: 20260602_0006
Create Date: 2026-06-24
"""

from __future__ import annotations

from alembic import op

revision = "20260624_0007"
down_revision = "20260602_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ingest.idx_documents_security_level")
    op.execute("ALTER TABLE ingest.documents DROP COLUMN IF EXISTS security_level")


def downgrade() -> None:
    op.execute("ALTER TABLE ingest.documents ADD COLUMN IF NOT EXISTS security_level VARCHAR(20) DEFAULT 'internal'")
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_documents_security_level ON ingest.documents (security_level)"
    )
