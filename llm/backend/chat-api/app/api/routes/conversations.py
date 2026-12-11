from uuid import UUID

from common.auth import CurrentUser
from common.errors import NotFoundError
from common.logging import get_logger
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import _is_admin, ensure_session_owned, get_current_user
from app.config import settings
from app.database import get_db
from app.models import ChatSession
from app.schemas.conversation import (
    ConversationCreate,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdate,
)
from app.worker_client import dispatch_delete_conversation_files, dispatch_rag_cleanup_session

logger = get_logger(__name__)

router = APIRouter()


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ConversationListResponse:
    """대화 세션 목록 — 익명은 user_id, 관리자는 admin_id로 본인 세션만 조회."""
    base = select(ChatSession).order_by(ChatSession.updated_at.desc())
    if _is_admin(user):
        base = base.where(
            ChatSession.admin_id == user.admin_id,
            ChatSession.tenant_id == settings.tenant_id,
        )
    else:
        base = base.where(
            ChatSession.user_id == UUID(user.user_id),
            ChatSession.tenant_id == settings.tenant_id,
        )

    total = await db.scalar(
        select(func.count()).select_from(base.subquery()),
    )
    total = total or 0

    items_q = await db.execute(
        base.offset((page - 1) * size).limit(size),
    )
    items = items_q.scalars().all()

    return ConversationListResponse(
        conversations=[ConversationResponse.model_validate(it) for it in items],
        total=total,
        page=page,
        size=size,
        has_next=(page * size) < total,
    )


@router.post("", response_model=ConversationResponse, status_code=201)
async def create_conversation(
    body: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ConversationResponse:
    """새 대화 세션 생성 — ``user_id`` 는 토큰의 sub 로 자동 주입 (Plan 007 D-1).

    Anonymous user 도 동일 흐름 — JWT role 만 다르고 ``user_id`` 컬럼은 늘 채워진다.
    """
    session = ChatSession(
        title=body.title,
        user_id=UUID(user.user_id),
        admin_id=user.admin_id if _is_admin(user) else None,
        tenant_id=settings.tenant_id,
        session_type=body.session_type,
    )
    db.add(session)
    await db.flush()
    await db.refresh(
        session,
        attribute_names=["message_count", "created_at", "updated_at"],
    )
    return ConversationResponse.model_validate(session)


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ConversationResponse:
    """대화 세션 상세 — 미존재 OR 타인 소유 → 404 (Plan 007 D-3)."""
    await ensure_session_owned(conversation_id, db=db, user=user)
    obj = await db.get(ChatSession, conversation_id)
    # ensure_session_owned guarantees existence; assert keeps type checker happy.
    assert obj is not None
    await db.refresh(obj, attribute_names=["message_count"])
    return ConversationResponse.model_validate(obj)


@router.put("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(
    conversation_id: UUID,
    body: ConversationUpdate,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ConversationResponse:
    """대화 세션 제목 수정 — 미존재 OR 타인 소유 → 404."""
    await ensure_session_owned(conversation_id, db=db, user=user)
    obj = await db.get(ChatSession, conversation_id)
    if obj is None:  # pragma: no cover - defensive: ensure_session_owned guarantees this
        raise NotFoundError("Conversation", str(conversation_id))
    obj.title = body.title
    await db.flush()
    await db.refresh(obj, attribute_names=["message_count", "updated_at"])
    return ConversationResponse.model_validate(obj)


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> Response:
    """대화 세션 삭제 — 미존재 OR 타인 소유 → 404. CASCADE: chat_messages, feedbacks.

    Plan 017: after the DB row is removed, fire-and-forget a
    ``rag.cleanup_session`` Celery task so rag-worker can prune the
    LangGraph Redis checkpoint keyed on this conversation id. The
    dispatch is wrapped in ``try/except`` so a broker outage never
    blocks the DELETE 204 — the checkpoint would simply age out via
    its 24h TTL instead.
    """
    await ensure_session_owned(conversation_id, db=db, user=user)
    obj = await db.get(ChatSession, conversation_id)
    if obj is None:  # pragma: no cover - defensive
        raise NotFoundError("Conversation", str(conversation_id))
    file_owner_user_id = str(obj.user_id)
    await db.delete(obj)

    try:
        dispatch_delete_conversation_files(conversation_id=str(conversation_id), user_id=file_owner_user_id)
    except Exception as exc:
        logger.warning(
            "conversation_file_cleanup_dispatch_failed",
            conversation_id=str(conversation_id),
            error=str(exc),
            error_type=type(exc).__name__,
        )

    try:
        dispatch_rag_cleanup_session(str(conversation_id))
    except Exception as exc:
        # Cleanup is best-effort; TTL is the backstop.
        logger.warning(
            "rag_cleanup_dispatch_failed",
            conversation_id=str(conversation_id),
            error=str(exc),
            error_type=type(exc).__name__,
        )

    return Response(status_code=204)
