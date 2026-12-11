"""Remove legacy global document checksum uniqueness.

Revision ID: 20260905_0012
Revises: 20260903_0011

The init SQL used to make checksum globally unique even though the canonical
Alembic schema only indexes it. A single source file can legitimately be
uploaded into separate tenants, organizations, or conversations. Identity and
access isolation are enforced by document_id and their explicit scope fields.
"""

from __future__ import annotations

from alembic import op

revision = "20260905_0012"
down_revision = "20260903_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE ingest.documents DROP CONSTRAINT IF EXISTS documents_checksum_key")


def downgrade() -> None:
    # Canonical Alembic revisions before this migration never created the
    # legacy init-only constraint. Reintroducing it would also fail once the
    # same file exists in more than one valid ownership context.
    pass
