from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models import Base

if TYPE_CHECKING:
    from app.models.conversation import ChatSession
    from app.models.feedback import Feedback


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        index=True,
    )
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    follow_up_questions: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    # "metadata"는 SQLAlchemy DeclarativeBase 예약어다.
    response_metadata: Mapped[dict | None] = mapped_column(JSONB)
    files: Mapped[list | None] = mapped_column(JSONB, nullable=True, default=None)
    # 프론트에서 렌더링하는 assistant 전용 rich payload다. 기존 데이터와 호환되도록 nullable로 둔다.
    rich_response: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Plan 019 (B-4): rag-worker owns assistant message persistence.
    # ``run_id`` is the per-execution UUID (minted by chat-api before
    # dispatch) used as the idempotency key for ``INSERT ... ON
    # CONFLICT (run_id) DO NOTHING``. ``status`` is the terminal
    # outcome of the worker run (``completed`` | ``failed``); the
    # ``queued`` / ``running`` states stay implicit in the Redis
    # Stream lifecycle and never reach the DB. ``error_code`` /
    # ``error_stage`` give ops a coarse failure classification on
    # the row itself. All four are nullable: legacy rows and user
    # messages keep ``NULL``s. New sync-path assistant messages also
    # receive a ``run_id`` for trace correlation, while streaming rows
    # use it additionally as the worker idempotency key.
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        unique=True,
        nullable=True,
    )
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    error_stage: Mapped[str | None] = mapped_column(String(50), nullable=True)
    request_message_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    error_provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    session: Mapped[ChatSession] = relationship(
        back_populates="messages",
        lazy="raise",
    )
    feedbacks: Mapped[list[Feedback]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        lazy="raise",
    )

    def __repr__(self) -> str:
        return f"<ChatMessage {self.id} role={self.role}>"
