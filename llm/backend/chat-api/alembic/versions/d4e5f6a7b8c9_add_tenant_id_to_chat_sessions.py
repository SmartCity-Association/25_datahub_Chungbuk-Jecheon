"""add tenant ownership to chat sessions

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-07-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.config import settings

revision: str = "d4e5f6a7b8c9"
down_revision: str | None = "c3d4e5f6a7b8"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _backfill_tenant_id() -> str:
    tenant_id = settings.tenant_id.strip()
    if not tenant_id:
        raise RuntimeError("TENANT_ID must be set before migrating chat_sessions")
    return tenant_id


def upgrade() -> None:
    op.add_column(
        "chat_sessions",
        sa.Column("tenant_id", sa.String(length=80), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE chat_sessions SET tenant_id = :tenant_id "
            "WHERE tenant_id IS NULL"
        ).bindparams(tenant_id=_backfill_tenant_id())
    )
    op.alter_column(
        "chat_sessions",
        "tenant_id",
        existing_type=sa.String(length=80),
        nullable=False,
    )
    op.create_index(
        op.f("ix_chat_sessions_tenant_id"),
        "chat_sessions",
        ["tenant_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_chat_sessions_tenant_id"), table_name="chat_sessions")
    op.drop_column("chat_sessions", "tenant_id")
