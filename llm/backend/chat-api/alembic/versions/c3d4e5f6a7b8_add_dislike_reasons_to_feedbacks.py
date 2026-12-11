"""add structured dislike reasons to feedbacks

Revision ID: c3d4e5f6a7b8
Revises: ee11f997635b
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | None = "ee11f997635b"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

_ALLOWED_REASONS_SQL = (
    "ARRAY['incorrect_or_incomplete','irrelevant_sources','missing_information','style_or_tone','other']::text[]"
)


def upgrade() -> None:
    op.add_column(
        "feedbacks",
        sa.Column("dislike_reasons", postgresql.ARRAY(sa.Text()), nullable=True),
    )
    op.execute(
        "UPDATE feedbacks "
        "SET dislike_reasons = ARRAY['other']::text[] "
        "WHERE rating = 'dislike' AND dislike_reasons IS NULL"
    )
    op.create_check_constraint(
        "ck_feedbacks_dislike_reasons_values",
        "feedbacks",
        f"dislike_reasons IS NULL OR dislike_reasons <@ {_ALLOWED_REASONS_SQL}",
    )
    op.create_check_constraint(
        "ck_feedbacks_reasons_only_for_dislike",
        "feedbacks",
        "rating = 'dislike' OR dislike_reasons IS NULL",
    )
    op.create_check_constraint(
        "ck_feedbacks_dislike_requires_reasons",
        "feedbacks",
        "rating <> 'dislike' OR (dislike_reasons IS NOT NULL AND cardinality(dislike_reasons) > 0)",
    )
    op.create_index(
        "ix_feedbacks_dislike_reasons_gin",
        "feedbacks",
        ["dislike_reasons"],
        unique=False,
        postgresql_using="gin",
        postgresql_where=sa.text("rating = 'dislike'"),
    )
    op.create_index(
        "ix_feedbacks_created_at_dislike",
        "feedbacks",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("rating = 'dislike'"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_feedbacks_created_at_dislike",
        table_name="feedbacks",
        postgresql_where=sa.text("rating = 'dislike'"),
    )
    op.drop_index(
        "ix_feedbacks_dislike_reasons_gin",
        table_name="feedbacks",
        postgresql_where=sa.text("rating = 'dislike'"),
        postgresql_using="gin",
    )
    op.drop_constraint("ck_feedbacks_dislike_requires_reasons", "feedbacks", type_="check")
    op.drop_constraint("ck_feedbacks_reasons_only_for_dislike", "feedbacks", type_="check")
    op.drop_constraint("ck_feedbacks_dislike_reasons_values", "feedbacks", type_="check")
    op.drop_column("feedbacks", "dislike_reasons")
