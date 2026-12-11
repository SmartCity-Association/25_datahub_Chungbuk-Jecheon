"""add run_id / status / error_code / error_stage to chat_messages

Revision ID: c2e3f4a5b6c7
Revises: a1f2c3d4e5b6
Create Date: 2026-04-24

Plan 019 (B-4): assistant message persistence is moving from chat-api
to rag-worker. Four new columns let the worker:

  * key INSERT idempotency on ``run_id`` (per-execution UUID minted
    by chat-api before dispatch),
  * record terminal outcome on the assistant row itself (``status =
    'completed' | 'failed'`` — queued/running stays implicit in
    the Redis Stream lifecycle),
  * persist a coarse failure classification (``error_code``,
    ``error_stage``) so ops can triage without grepping logs.

All four columns are NULLABLE on purpose:

  * Legacy rows (pre-migration) and user messages keep ``NULL``s.
  * The synchronous (stream=False) path also keeps ``NULL``s — it
    inherits the old "best-effort, no idempotency" semantics.
  * The streaming path is the only writer that fills these in, and
    it always does so as part of the same transaction as the row
    INSERT.

A UNIQUE index on ``run_id`` (with ``WHERE run_id IS NOT NULL`` so
NULLs from the legacy paths don't collide) enforces idempotency at
the DB level — the worker uses ``INSERT ... ON CONFLICT (run_id) DO
NOTHING`` which relies on this constraint.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "c2e3f4a5b6c7"
down_revision: str | None = "a1f2c3d4e5b6"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("run_id", UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column("status", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column("error_code", sa.String(length=50), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column("error_stage", sa.String(length=50), nullable=True),
    )
    # Partial unique index — predicate ``run_id IS NOT NULL`` so legacy
    # rows (NULL ``run_id``) don't collide. The worker's ``INSERT ...
    # ON CONFLICT (run_id) DO NOTHING`` resolves through this index.
    op.create_index(
        "uq_chat_messages_run_id",
        "chat_messages",
        ["run_id"],
        unique=True,
        postgresql_where=sa.text("run_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_chat_messages_run_id",
        table_name="chat_messages",
        postgresql_where=sa.text("run_id IS NOT NULL"),
    )
    op.drop_column("chat_messages", "error_stage")
    op.drop_column("chat_messages", "error_code")
    op.drop_column("chat_messages", "status")
    op.drop_column("chat_messages", "run_id")
