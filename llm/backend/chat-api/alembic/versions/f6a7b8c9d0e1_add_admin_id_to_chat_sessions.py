"""add admin_id to chat_sessions

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("chat_sessions", sa.Column("admin_id", sa.String(length=200), nullable=True))
    op.create_index(
        "ix_chat_sessions_admin_id",
        "chat_sessions",
        ["admin_id"],
        unique=False,
        postgresql_where=sa.text("admin_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_chat_sessions_admin_id", table_name="chat_sessions")
    op.drop_column("chat_sessions", "admin_id")
