"""add LLM quality linkage and report indexes

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-08-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: str | None = "d4e5f6a7b8c9"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("request_message_id", UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column("error_provider", sa.String(length=30), nullable=True),
    )
    op.create_foreign_key(
        "fk_chat_messages_request_message_id_chat_messages",
        "chat_messages",
        "chat_messages",
        ["request_message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_chat_messages_request_message_id",
        "chat_messages",
        ["request_message_id"],
        postgresql_where=sa.text("request_message_id IS NOT NULL"),
    )
    op.create_index(
        "ix_chat_messages_quality_period",
        "chat_messages",
        ["created_at"],
        postgresql_where=sa.text("role = 'assistant'"),
    )
    op.create_index(
        "ix_chat_messages_quality_status",
        "chat_messages",
        ["status", "created_at"],
        postgresql_where=sa.text("role = 'assistant'"),
    )
    op.create_index(
        "ix_chat_messages_quality_error",
        "chat_messages",
        ["error_provider", "error_code", "created_at"],
        postgresql_where=sa.text("status = 'failed'"),
    )


def downgrade() -> None:
    op.drop_index("ix_chat_messages_quality_error", table_name="chat_messages")
    op.drop_index("ix_chat_messages_quality_status", table_name="chat_messages")
    op.drop_index("ix_chat_messages_quality_period", table_name="chat_messages")
    op.drop_index("ix_chat_messages_request_message_id", table_name="chat_messages")
    op.drop_constraint(
        "fk_chat_messages_request_message_id_chat_messages",
        "chat_messages",
        type_="foreignkey",
    )
    op.drop_column("chat_messages", "error_provider")
    op.drop_column("chat_messages", "request_message_id")
