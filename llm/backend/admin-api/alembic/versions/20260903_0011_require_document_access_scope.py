"""Require access scope on legacy-initialized document tables.

Revision ID: 20260903_0011
Revises: 20260903_0010

Legacy init SQL allowed NULL, unlike the original Alembic table definition.
The scalar conversion's existing_nullable flag did not change that constraint.
Fail on any remaining NULL instead of assigning an inferred access policy.
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260903_0011"
down_revision = "20260903_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("documents", "chunks"):
        op.alter_column(table, "access_scope", schema="ingest", existing_type=sa.String(10), nullable=False)


def downgrade() -> None:
    for table in ("documents", "chunks"):
        op.alter_column(table, "access_scope", schema="ingest", existing_type=sa.String(10), nullable=True)
