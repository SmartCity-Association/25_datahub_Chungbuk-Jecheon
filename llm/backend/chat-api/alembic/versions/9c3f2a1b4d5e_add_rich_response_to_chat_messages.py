"""chat_messages에 rich_response 추가

Revision ID: 9c3f2a1b4d5e
Revises: c2e3f4a5b6c7
Create Date: 2026-04-23 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "9c3f2a1b4d5e"
down_revision: str | None = "c2e3f4a5b6c7"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    # assistant 응답의 JSON/Markdown/Text 렌더 계약을 저장할 JSONB 컬럼을 추가한다.
    op.add_column(
        "chat_messages",
        sa.Column("rich_response", JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    # 롤백 시 Rich Response 저장 컬럼만 제거하고 기존 메시지 본문은 유지한다.
    op.drop_column("chat_messages", "rich_response")
