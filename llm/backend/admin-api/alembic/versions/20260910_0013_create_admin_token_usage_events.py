"""Create admin.token_usage_events for Postgres-backed token limit tracking.

Revision ID: 20260910_0013
Revises: 20260907_0013

Token usage was previously tracked as daily counters in Redis with a
14-day TTL. Admins may want to widen the limit window (e.g. 30 days)
beyond what Redis retains, so usage is now logged as append-only rows
in Postgres instead. The ``usage_date`` index (covering ``token_count``)
keeps the ``SUM(token_count) WHERE usage_date >= ...`` read used by
``check_token``/``TokenUsageService`` an index-only range scan bounded
by the configured window, regardless of how much history accumulates.

``feature/RL-225`` (nl2sql) branched its own migration off the same
parent (``20260905_0012``) and merged into develop first, so this one
is rebased onto that migration's head (``20260907_0013``) instead of
their shared original parent, keeping a single linear head.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20260910_0013"
down_revision = "20260907_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # admin 스키마는 20260528_0002에서 만들어지지만, CI의 admin ingest 마이그레이션
    # smoke test(scripts/compose/tests/test_admin_ingest_migrations.sh)는 그 마이그레이션을
    # 건너뛰고 20260901_0008로 바로 stamp하는 방식이라 실제로는 admin 스키마가 없는 채로
    # 시작한다 — 20260528_0004가 ingest 스키마에 대해 이미 쓰고 있는 것과 동일한 방어 패턴.
    op.execute("CREATE SCHEMA IF NOT EXISTS admin")
    op.create_table(
        "token_usage_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False, server_default=sa.text("CURRENT_DATE")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="admin",
    )
    op.create_index(
        "ix_admin_token_usage_events_usage_date",
        "token_usage_events",
        ["usage_date"],
        schema="admin",
        postgresql_include=["token_count"],
    )


def downgrade() -> None:
    op.drop_index("ix_admin_token_usage_events_usage_date", table_name="token_usage_events", schema="admin")
    op.drop_table("token_usage_events", schema="admin")
