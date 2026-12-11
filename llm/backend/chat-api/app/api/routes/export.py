from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from io import StringIO
from uuid import UUID

from common.auth import CurrentUser
from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_session_owned, get_current_user
from app.database import get_db
from app.models import ChatMessage, ChatSession
from app.services.pdf_export import render_text_export_pdf

router = APIRouter()


class ExportFormat(str, Enum):
    TEXT = "text"
    PDF = "pdf"


# ── helpers ─────────────────────────────────────────────


def _format_iso(ts: datetime) -> str:
    """Render a timestamp as ``YYYY-MM-DD HH:MM:SS UTC`` (always UTC)."""
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _render_text(session: ChatSession, messages: list[ChatMessage]) -> str:
    """Serialise a conversation to the text format defined in Plan 006 D-5.

    Header lines start with ``#`` (looks like markdown but is plain text).
    Per-message blocks are separated by a horizontal rule ``─`` so that
    the body remains readable in monospaced viewers.
    """
    buf = StringIO()
    title = session.title or "(제목 없음)"
    now = _format_iso(datetime.now(timezone.utc))

    buf.write(f"# {title}\n")
    buf.write(f"# Conversation ID: {session.id}\n")
    buf.write(f"# Created: {_format_iso(session.created_at)}\n")
    buf.write(f"# Exported: {now}\n")
    buf.write(f"# Messages: {len(messages)}\n")
    buf.write("\n")

    for m in messages:
        buf.write("─────────────────────────────────\n")
        buf.write(f"[{m.role} @ {_format_iso(m.created_at)}]\n")
        buf.write((m.content or "").rstrip())
        buf.write("\n")

        if m.sources:
            buf.write("\nSources:\n")
            for i, s in enumerate(m.sources, start=1):
                title_s = s.get("document_title", "")
                score = s.get("similarity_score", 0.0)
                excerpt = (s.get("chunk_content") or "").strip().replace("\n", " ")
                if len(excerpt) > 200:
                    excerpt = excerpt[:200] + "..."
                buf.write(f"  {i}. {title_s} (similarity: {score:.2f})\n")
                if excerpt:
                    buf.write(f'     "{excerpt}"\n')

        if m.follow_up_questions:
            buf.write("\nFollow-up:\n")
            for q in m.follow_up_questions:
                buf.write(f"  - {q}\n")

        buf.write("\n")

    return buf.getvalue()


# ── GET /export/{conversation_id} ───────────────────────


@router.get("/{conversation_id}")
async def export_conversation(
    conversation_id: UUID,
    fmt: ExportFormat = Query(ExportFormat.TEXT, alias="format"),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> Response:
    """대화 내보내기 — text 또는 pdf 형식으로 대화 내용을 내려준다.

    Plan 007 D-3: 미존재 OR 타인 소유 cid → 404.
    """
    await ensure_session_owned(conversation_id, db=db, user=user)

    session = await db.get(ChatSession, conversation_id)
    # _ensure_session_exists guarantees non-null but mypy/ruff cannot infer it.
    assert session is not None

    messages_q = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == conversation_id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc()),
    )
    messages = list(messages_q.scalars().all())

    body = _render_text(session, messages)

    if fmt is ExportFormat.PDF:
        filename = f"conversation-{conversation_id}.pdf"
        return Response(
            content=render_text_export_pdf(body, title=session.title),
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )

    filename = f"conversation-{conversation_id}.txt"
    return PlainTextResponse(
        content=body,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
