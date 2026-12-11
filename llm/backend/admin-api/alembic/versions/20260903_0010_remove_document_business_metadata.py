"""Remove retired document business attributes after readers/writers are deployed.

Revision ID: 20260903_0010
Revises: 20260901_0009

Back up metadata before upgrade. Downgrade restores the nullable schema only;
removed values require restoring that backup. Qdrant cleanup is a separate step.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260903_0010"
down_revision = "20260901_0009"
branch_labels = None
depends_on = None

_FIELDS = {
    "department": sa.String(200),
    "business_name": sa.String(300),
    "year": sa.Integer(),
    "region": sa.String(120),
    "document_type": sa.String(120),
    "published_date": sa.Date(),
    "effective_date": sa.Date(),
    "version": sa.String(80),
    "business_domain": sa.String(200),
}


def upgrade() -> None:
    # No CASCADE: unexpected external dependencies must stop the migration.
    for name in _FIELDS:
        op.drop_column("documents", name, schema="ingest")
    keys = [f"{prefix}{field}" for prefix in ("", "admin_", "ingest_") for field in _FIELDS]
    literals = ", ".join(f"'{key}'" for key in keys)
    op.execute(f"UPDATE ingest.documents SET parser_metadata = parser_metadata - ARRAY[{literals}]::text[]")


def downgrade() -> None:
    for name, column_type in _FIELDS.items():
        op.add_column("documents", sa.Column(name, column_type, nullable=True), schema="ingest")
    for name in ("department", "document_type", "year"):
        op.create_index(f"ix_ingest_documents_{name}", "documents", [name], schema="ingest")
