"""add session_type to chat_sessions

Revision ID: d3e4f5a6b7c8
Revises: c2e3f4a5b6c7
Create Date: 2026-06-23
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d3e4f5a6b7c8"
down_revision: str | None = "9c3f2a1b4d5e"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column(
            "session_type",
            sa.String(20),
            server_default="CONVERSATION",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_sessions", "session_type")
