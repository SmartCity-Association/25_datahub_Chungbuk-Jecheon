"""optimize administrator chat history index

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-09-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_chat_sessions_admin_id", table_name="chat_sessions")
    op.execute(
        """
        CREATE INDEX idx_chat_sessions_admin
        ON chat_sessions (admin_id, updated_at DESC)
        WHERE admin_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index("idx_chat_sessions_admin", table_name="chat_sessions")
    op.execute(
        """
        CREATE INDEX ix_chat_sessions_admin_id
        ON chat_sessions (admin_id)
        WHERE admin_id IS NOT NULL
        """
    )
