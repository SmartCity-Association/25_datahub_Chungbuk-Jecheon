"""add partial unique index on feedbacks(message_id, user_id)

Revision ID: a1f2c3d4e5b6
Revises: 11864c7cef47
Create Date: 2026-04-19

Plan 007 D-6 / D-10:
  * Partial unique index — predicate ``user_id IS NOT NULL`` so legacy
    rows inserted before Plan 007 (where ``user_id`` was always NULL)
    do not block the upgrade.
  * Combined with ``INSERT ... ON CONFLICT (message_id, user_id) DO UPDATE``
    in ``app.api.routes.feedback.create_feedback`` this makes the POST
    endpoint idempotent per ``(message_id, user_id)`` pair.
  * No backfill — ``chat_sessions.user_id`` / ``feedbacks.user_id`` stay
    nullable at the schema level until a future plan does the data fix
    and tightens the column to NOT NULL.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a1f2c3d4e5b6"
down_revision: str | None = "11864c7cef47"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_feedbacks_message_user",
        "feedbacks",
        ["message_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_feedbacks_message_user",
        table_name="feedbacks",
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
