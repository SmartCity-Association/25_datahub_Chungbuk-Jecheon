from __future__ import annotations

# 이 프로젝트의 기존 라우트는 FastAPI 의존성을 `Depends(...)`, `Query(...)` 기본값으로 선언한다.
# Ruff B008은 이 패턴을 경고하지만 FastAPI에서는 의도된 사용 방식이라 이 파일에서는 예외 처리한다.
# `Annotated[...]` 방식 전환은 라우트 전체 스타일을 맞추는 리팩터링에서 한 번에 진행한다.
# ruff: noqa: B008
from uuid import UUID

import sqlalchemy as sa
from common.auth import CurrentUser
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    ensure_message_owned,
    ensure_session_owned,
    get_current_user,
)
from app.database import get_db
from app.models import ChatMessage, Feedback
from app.schemas.feedback import (
    FeedbackCreate,
    FeedbackListResponse,
    FeedbackResponse,
    Rating,
)
from app.telemetry import telemetry

router = APIRouter()


# ── POST /feedback ──────────────────────────────────────


@router.post("", response_model=FeedbackResponse)
async def create_feedback(
    body: FeedbackCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> FeedbackResponse:
    """답변 피드백 — UPSERT (idempotent per (message_id, user_id)).

    Plan 007 D-6:
      * 같은 ``(message_id, user_id)`` 조합으로 두 번째 호출이 오면 기존 row 의
        ``rating`` / ``comment`` / ``created_at`` 가 갱신된다 (한 user 가 자기
        의견을 바꾸는 시나리오 = 1행 유지).
      * 응답 코드: 신규 INSERT → 201, 기존 row UPDATE → 200. PostgreSQL 의
        ``xmax = 0`` trick 으로 fresh-INSERT 인지 판별. (xmax 는 row 가 update
        되었거나 lock 된 경우 그 transaction id 를 들고 있고, 새로 만들어진
        row 는 0 이다.)
      * 미존재 message OR 타인 소유 message → 404 (Plan 007 D-3).
    """
    await ensure_message_owned(body.message_id, db=db, user=user)

    user_uuid = UUID(user.user_id)
    dislike_reasons = [reason.value for reason in body.dislike_reasons] if body.dislike_reasons is not None else None
    stmt = (
        pg_insert(Feedback)
        .values(
            message_id=body.message_id,
            user_id=user_uuid,
            rating=body.rating.value,
            comment=body.comment,
            dislike_reasons=dislike_reasons,
        )
        .on_conflict_do_update(
            # Match the partial unique index uq_feedbacks_message_user defined
            # in the alembic revision (postgresql_where=user_id IS NOT NULL).
            index_elements=[Feedback.message_id, Feedback.user_id],
            index_where=Feedback.user_id.isnot(None),
            set_={
                "rating": body.rating.value,
                "comment": body.comment,
                "dislike_reasons": dislike_reasons,
                # Bump created_at so list_feedback's DESC ordering surfaces
                # the most recently-changed feedback first.
                "created_at": func.now(),
            },
        )
        .returning(
            Feedback.id,
            Feedback.message_id,
            Feedback.user_id,
            Feedback.rating,
            Feedback.comment,
            Feedback.dislike_reasons,
            Feedback.created_at,
            sa.literal_column("xmax = 0").label("inserted"),
        )
    )
    row = (await db.execute(stmt)).one()
    response.status_code = 201 if row.inserted else 200
    trace_id = body.langfuse_trace_id
    if not trace_id:
        message_metadata = await db.scalar(
            select(ChatMessage.response_metadata).where(
                ChatMessage.id == body.message_id,
            ),
        )
        if isinstance(message_metadata, dict):
            raw_trace_id = message_metadata.get("langfuse_trace_id")
            trace_id = str(raw_trace_id).strip() if raw_trace_id else None
    if trace_id:
        telemetry_comment = body.comment
        if dislike_reasons:
            reasons_prefix = f"[reasons={','.join(dislike_reasons)}]"
            telemetry_comment = f"{reasons_prefix} {body.comment}" if body.comment else reasons_prefix
        telemetry.create_feedback_score(
            trace_id=trace_id,
            value=1.0 if body.rating == Rating.LIKE else 0.0,
            comment=telemetry_comment,
        )
    return FeedbackResponse(
        id=row.id,
        message_id=row.message_id,
        user_id=row.user_id,
        rating=row.rating,
        comment=row.comment,
        dislike_reasons=row.dislike_reasons,
        created_at=row.created_at,
    )


# ── GET /feedback/{conversation_id} ─────────────────────


@router.get("/{conversation_id}", response_model=FeedbackListResponse)
async def list_feedback(
    conversation_id: UUID,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> FeedbackListResponse:
    """대화 세션의 피드백 목록 조회 (created_at DESC, page/size 페이지네이션).

    Plan 006 D-3: ``feedbacks`` 에는 session_id 가 없어 ChatMessage JOIN.
    Plan 007 D-3: 미존재 OR 타인 소유 cid → 404.
    """
    await ensure_session_owned(conversation_id, db=db, user=user)

    base = (
        select(Feedback)
        .join(ChatMessage, Feedback.message_id == ChatMessage.id)
        .where(ChatMessage.session_id == conversation_id)
    )

    total = await db.scalar(
        select(func.count()).select_from(base.subquery()),
    )
    total = total or 0

    items_q = await db.execute(
        base.order_by(Feedback.created_at.desc(), Feedback.id.desc()).offset((page - 1) * size).limit(size),
    )
    items = items_q.scalars().all()

    return FeedbackListResponse(
        conversation_id=conversation_id,
        feedbacks=[FeedbackResponse.model_validate(f) for f in items],
        total=total,
        page=page,
        size=size,
        has_next=(page * size) < total,
    )
