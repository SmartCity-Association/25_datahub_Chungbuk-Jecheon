"""Add NL2SQL dataset fields to ingest documents.

Revision ID: 20260907_0013
Revises: 20260905_0012

Adds the columns needed to reuse the existing file-management table
(``ingest.documents``) for NL2SQL CSV datasets alongside RAG PDF documents:
``table_name`` (the generated physical RDB table holding the dataset rows),
``column_list`` (auto-generated column name/type text, admin-editable
descriptions folded in later), and ``description`` (a one-line, admin-entered
summary of the dataset). All three are optional so existing RAG documents are
unaffected.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260907_0013"
down_revision = "20260905_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("table_name", sa.Text(), nullable=True), schema="ingest")
    op.add_column("documents", sa.Column("column_list", sa.Text(), nullable=True), schema="ingest")
    op.add_column("documents", sa.Column("description", sa.Text(), nullable=True), schema="ingest")


def downgrade() -> None:
    op.drop_column("documents", "description", schema="ingest")
    op.drop_column("documents", "column_list", schema="ingest")
    op.drop_column("documents", "table_name", schema="ingest")
