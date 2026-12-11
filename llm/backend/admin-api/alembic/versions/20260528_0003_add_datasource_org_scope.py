"""add datasource organization scope

Revision ID: 20260528_0003
Revises: 20260528_0002
Create Date: 2026-05-28
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260528_0003"
down_revision = "20260528_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("data_sources", sa.Column("organization_code", sa.String(length=80), nullable=True), schema="admin")
    op.create_index("ix_admin_data_sources_organization_code", "data_sources", ["organization_code"], schema="admin")


def downgrade() -> None:
    op.drop_index("ix_admin_data_sources_organization_code", table_name="data_sources", schema="admin")
    op.drop_column("data_sources", "organization_code", schema="admin")
