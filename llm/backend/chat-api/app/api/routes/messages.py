from __future__ import annotations

# 이 프로젝트의 기존 라우트는 FastAPI 의존성을 `Depends(...)`, `Query(...)` 기본값으로 선언한다.
# Ruff B008은 이 패턴을 경고하지만 FastAPI에서는 의도된 사용 방식이라 이 파일에서는 예외 처리한다.
# `Annotated[...]` 방식 전환은 라우트 전체 스타일을 맞추는 리팩터링에서 한 번에 진행한다.
# ruff: noqa: B008
import asyncio
import contextlib
from collections.abc import AsyncGenerator
from typing import Any
from uuid import UUID, uuid4

from common.auth import CurrentUser
from common.errors import ExternalServiceError, NotFoundError, StreamGoneError
from common.kpi_events import infer_kpi_event_type, record_kpi_event
from common.logging import get_logger
from common.privacy import redact_pii
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_session_owned, get_current_user
from app.config import settings
from app.database import get_db
from app.metrics import (
    SSE_ROUTE_MESSAGES_RESUME,
    SseStreamTracker,
    record_anonymous_chat_used,
)
from app.models import ChatMessage, ChatSession
from app.schemas.message import (
    MESSAGE_LIST_RESPONSE_EXAMPLE,
    MESSAGE_RESPONSE_EXAMPLE,
    SSE_RICH_RESPONSE_EXAMPLE,
    MessageCreate,
    MessageListResponse,
)
from app.schemas.retrieval import validate_retrieval_business_metadata
from app.services.kpi_intents import with_kpi_intent
from app.services.message_dispatch import (
    dispatch_rag_query,
    dispatch_rag_query_stream,
)
from app.services.message_persistence import (
    bump_session_updated_at,
    insert_failed_assistant_message,
    insert_user_message,
)
from app.services.message_service import coerce_rich_response, serialize_message
from app.services.message_streaming import (
    build_message_streaming_response,
)
from app.services.model_status import ensure_chat_model_ready
from app.services.portal_admin import get_portal_admin
from app.services.redis_provider import get_redis_client
from app.services.sse_contract import (
    build_retryable_rich_response_error,
    format_sse_frame,
    normalize_rich_response_event,
    parse_sse_payload,
)
from app.services.stream_relay import (
    StreamRelay,
    expire_stream,
    parse_last_event_id,
)
from app.telemetry import telemetry

router = APIRouter()
logger = get_logger(__name__)

DOCUMENT_SESSION_TYPE = "DOCUMENT"
SERVER_CONTROLLED_SEARCH_FIELDS = frozenset(
    {"tenant_id", "search_active", "access_scope", "is_conversation", "conversation_id"}
)


def _record_anonymous_chat_use(
    user: CurrentUser,
    *,
    route: str,
    session_id: str,
    stream: bool,
    run_id: str | None = None,
) -> None:
    if user.role != "anonymous":
        return
    record_anonymous_chat_used()
    logger.info(
        "anonymous_chat_used",
        user_id=user.user_id,
        role=user.role,
        route=route,
        session_id=session_id,
        stream=stream,
        run_id=run_id,
    )


def _with_session_access_scope(
    retrieval_options: dict[str, Any] | None,
    *,
    session_type: str | None,
) -> dict[str, Any]:
    options = dict(retrieval_options or {})
    validate_retrieval_business_metadata(options)
    metadata_filters = dict(options.get("metadata_filters") or {})
    for field in SERVER_CONTROLLED_SEARCH_FIELDS:
        metadata_filters.pop(field, None)

    if (session_type or "CONVERSATION").upper() == DOCUMENT_SESSION_TYPE:
        options["access_scope_mode"] = "conversation_only"
    else:
        options.pop("access_scope_mode", None)

    if metadata_filters:
        options["metadata_filters"] = metadata_filters
    else:
        options.pop("metadata_filters", None)
    return options


async def _record_llm_kpi_event_if_marked(
    db: AsyncSession,
    *,
    user: CurrentUser,
    conversation_id: UUID,
    run_id: UUID | str | None,
    metadata: dict | None,
) -> None:
    try:
        event_type = infer_kpi_event_type(metadata)
        if event_type is None:
            return
        event_key = f"{event_type}:{run_id or conversation_id}"
        await record_kpi_event(
            db,
            event_type=event_type,
            event_key=event_key,
            user_id=user.user_id,
            subject_type="chat_session",
            subject_id=str(conversation_id),
            metadata={
                "run_id": str(run_id) if run_id else None,
                "session_id": str(conversation_id),
                "langfuse_trace_id": (metadata or {}).get("langfuse_trace_id"),
                "intent": (metadata or {}).get("intent"),
                "category": (metadata or {}).get("category"),
                "kpi_event_type": (metadata or {}).get("kpi_event_type"),
                "kpi_intent": (metadata or {}).get("kpi_intent"),
            },
        )
    except Exception as exc:
        logger.warning(
            "kpi_event_record_failed",
            error=str(exc),
            session_id=str(conversation_id),
            run_id=str(run_id) if run_id else None,
        )


_SEND_MESSAGE_RESPONSES = {
    200: {
        "description": (
            "`stream=false`면 MessageResponse JSON을 반환하고, "
            "`stream=true`면 text/event-stream으로 token, rich_response, done 이벤트를 반환한다."
        ),
        "content": {
            "application/json": {
                "schema": {"$ref": "#/components/schemas/MessageResponse"},
                "examples": {
                    "richResponseJson": {
                        "summary": "동기 응답 - JSON block rich_response",
                        "value": MESSAGE_RESPONSE_EXAMPLE,
                    },
                },
            },
            "text/event-stream": {
                "schema": {"type": "string"},
                "examples": {
                    "richResponseEvent": {
                        "summary": "스트리밍 응답 - rich_response 이벤트",
                        "value": SSE_RICH_RESPONSE_EXAMPLE,
                    },
                },
            },
        },
    },
}

_STREAMING_RESPONSES = {
    200: {
        "description": (
            "메시지 전달용 Server-Sent Events 스트림. `rich_response` 이벤트의 data는 Rich Response V2 payload다."
        ),
        "content": {
            "text/event-stream": {
                "schema": {"type": "string"},
                "examples": {
                    "richResponseEvent": {
                        "summary": "재연결 스트림 - rich_response 이벤트",
                        "value": SSE_RICH_RESPONSE_EXAMPLE,
                    },
                },
            },
        },
    },
}

_LIST_MESSAGES_RESPONSES = {
    200: {
        "description": "대화 세션 메시지 목록",
        "content": {
            "application/json": {
                "examples": {
                    "messageListWithRichResponse": {
                        "summary": "저장된 Rich Response V2 메시지",
                        "value": MESSAGE_LIST_RESPONSE_EXAMPLE,
                    },
                },
            },
        },
    },
}


# ── 보조 함수 ────────────────────────────────────────────


async def _ensure_session_exists(db: AsyncSession, conversation_id: UUID) -> None:
    """부모 ChatSession이 없으면 NotFoundError를 발생시킨다.

    Plan 007 이후 라우트에서는 이 헬퍼 대신 ``app.api.deps``의
    ``ensure_session_owned``를 호출해 소유권까지 함께 검사해야 한다.
    지금은 ``app.api.routes.feedback``가 ``ensure_message_owned``의
    fallback 경로에서 아직 import하고 있어서 남겨두었고, 이후
    리팩터링에서 deps 모듈 기준으로 정리하는 것이 맞다.
    """
    exists = await db.scalar(
        select(func.count(ChatSession.id)).where(ChatSession.id == conversation_id),
    )
    if not exists:
        raise NotFoundError("Conversation", str(conversation_id))


# Plan 009 D-11 / Plan 019: factory exposed at module scope so tests
# can monkey-patch it with a fake relay that emits canned events
# without booting Redis. The ``on_event`` hook was removed in Plan
# 019 (B-4) — chat-api no longer accumulates the assistant row, so
# the relay is a pure transport now.
def build_stream_relay(stream_key: str) -> StreamRelay:
    """요청 범위 Redis client에 연결된 :class:`StreamRelay`를 반환한다.

    라우트에서 ``StreamRelay``를 바로 생성하지 않고 얇은 함수로 감싸둬서,
    테스트의 ``patch_dispatch``가 결정적인 구현으로 쉽게 교체할 수 있게
    한다.
    """
    return StreamRelay(get_redis_client(), stream_key=stream_key)


async def _finalize_stream(relay: StreamRelay, stream_key: str) -> None:
    """fetcher가 비워질 때까지 기다린 뒤 stream key를 EXPIRE한다.

    Plan 019 이후 assistant message 저장은 rag-worker가 담당한다.
    따라서 chat-api의 finalize 단계는 진행 중인 XREAD를 비우고 Redis Stream
    TTL을 거는 전송 정리 작업만 수행한다.
    """
    await relay.wait_drained(timeout=settings.stream_timeout_sec + 5)
    with contextlib.suppress(Exception):
        await expire_stream(get_redis_client(), stream_key)


# ── GET /messages/{conversation_id} ─────────────────────


@router.get(
    "/{conversation_id}",
    response_model=MessageListResponse,
    summary="메시지 목록 조회",
    response_description="대화 세션에 저장된 메시지 목록",
    responses=_LIST_MESSAGES_RESPONSES,
)
async def list_messages(
    conversation_id: UUID,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> MessageListResponse:
    """대화 세션의 메시지 이력 조회 (created_at DESC, page/size).

    Plan 007 D-3: 미존재 OR 타인 소유 → 404 (구분 안함).
    """
    await ensure_session_owned(conversation_id, db=db, user=user)

    total = await db.scalar(
        select(func.count(ChatMessage.id)).where(
            ChatMessage.session_id == conversation_id,
        ),
    )
    total = total or 0

    items_q = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == conversation_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .offset((page - 1) * size)
        .limit(size),
    )
    items = items_q.scalars().all()

    return MessageListResponse(
        conversation_id=conversation_id,
        messages=[serialize_message(m) for m in items],
        total=total,
        page=page,
        size=size,
        has_next=(page * size) < total,
    )


# ── POST /messages/{conversation_id} ────────────────────


@router.post(
    "/{conversation_id}",
    response_model=None,
    summary="메시지 전송",
    response_description="동기 MessageResponse 또는 SSE 스트림",
    responses=_SEND_MESSAGE_RESPONSES,
)
async def send_message(
    conversation_id: UUID,
    body: MessageCreate,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
    portal_admin: bool = Depends(get_portal_admin),
):
    """메시지 전송 — 사용자 메시지를 INSERT한 뒤 rag-worker에 디스패치한다.

    `stream=false`이면 assistant `MessageResponse`를 JSON으로 반환한다.
    `stream=true`이면 SSE 스트림을 반환하며, 완료 전 `rich_response` 이벤트를
    V2 payload로 전달한다.

    Rich Response V2 규칙:
      * `format`은 `json`, `markdown`, `text` 중 하나다.
      * `json` content는 `button`, `list`, `card` block을 담는다.
      * action은 `key`, `text`만 사용한다.
      * `html`, `value`, `payload`는 허용하지 않는다.
      * 버튼 클릭 요청은 `selected_action: {key, text}`로 선택 값을 함께 보낼 수 있다.

    저장 순서는 Plan 005 D-1을 따른다.
      1. 부모 session이 존재하고 ``user`` 소유인지 확인한다.
         (Plan 007 D-3, 둘 다 실패 시 404로 통일)
      2. user message를 INSERT하고 session.updated_at을 갱신한다.
      3a. stream=True  → user row를 즉시 commit하고 SSE generator를 반환한다.
                          내부적으로 Plan 009의 :class:`StreamRelay`가
                          Redis Stream을 ``done``/``error``까지 소비한다.
                          assistant row 저장은 rag-worker가 ``run_id`` 기준으로
                          담당한다. (Plan 019)
      3b. stream=False → 워커 결과를 최대 120초 기다린 뒤 assistant row를
                          INSERT하고 MessageResponse를 반환한다.
    """
    await ensure_session_owned(conversation_id, db=db, user=user)
    ensure_chat_model_ready()
    # 포털이 인정한 관리자만 검색 범위가 넓어진다. 세션 소유권 등 다른 권한은 그대로다.
    search_role = "admin" if portal_admin else user.role
    session = await db.get(ChatSession, conversation_id)
    if session is None:  # pragma: no cover - ensure_session_owned guarantees this
        raise NotFoundError("Conversation", str(conversation_id))
    _record_anonymous_chat_use(
        user,
        route="POST /messages/{conversation_id}",
        session_id=str(conversation_id),
        stream=body.stream,
    )
    selected_action = body.selected_action.model_dump(mode="json") if body.selected_action is not None else None
    retrieval_options = _with_session_access_scope(
        with_kpi_intent(None, selected_action=selected_action),
        session_type=session.session_type,
    )
    retrieval_options["is_rag"] = body.is_rag
    if body.selected_menu is not None:
        retrieval_options["selected_menu"] = body.selected_menu
    if body.selected_area_name is not None:
        retrieval_options["selected_area_name"] = body.selected_area_name
    files_data = [f.model_dump(mode="json", exclude_none=True) for f in body.files] if body.files else None
    user_message = await insert_user_message(
        db, conversation_id, body.content, selected_action=selected_action, files=files_data
    )
    await bump_session_updated_at(db, conversation_id)
    # 워커 디스패치 전에 user message INSERT를 먼저 commit한다.
    # sync 경로에서 워커가 실패하거나, stream 경로에서 generator가 중간에
    # 취소되더라도 사용자 질문은 남아 있어야 한다. 그렇지 않으면 의존성
    # 스코프 rollback에 의해 메시지 자체가 사라진다. (Plan 005 D-1)
    # Commit the user-message INSERT *before* dispatching to the worker. If
    # the worker raises (sync path) or the SSE generator is cancelled mid-
    # flight (stream path), the user's question must still be persisted —
    # otherwise the dependency-scope rollback would erase it. Plan 005 D-1.
    await db.commit()

    if body.stream:
        return _build_streaming_response(
            conversation_id,
            body.content,
            body.content,
            user_message.id,
            user_role=search_role,
            user_id=user.user_id,
            retrieval_options=retrieval_options,
        )

    # ── Synchronous path ──
    run_id = uuid4()
    with telemetry.start_trace(
        name="chat_api.messages.sync_query",
        user_id=user.user_id,
        session_id=str(conversation_id),
        metadata={
            "conversation_id": str(conversation_id),
            "run_id": str(run_id),
            "stream": False,
        },
        input_payload={
            "question": body.content,
        },
    ) as trace:
        result = dispatch_rag_query(
            question=body.content,
            session_id=str(conversation_id),
            request_message_id=str(user_message.id),
            run_id=str(run_id),
            user_role=search_role,
            retrieval_options=retrieval_options,
            trace_context={
                **trace.context(),
                "run_id": str(run_id),
                "conversation_id": str(conversation_id),
            },
        )
        try:
            answer = redact_pii(await asyncio.to_thread(result.get, timeout=120))
            trace.add_event("rag_query_completed", metadata={"status": "ok"})
        except Exception as exc:
            trace.add_event(
                "rag_query_failed",
                metadata={"error_type": type(exc).__name__, "error": str(exc)},
            )
            try:
                await insert_failed_assistant_message(
                    db,
                    conversation_id,
                    run_id=run_id,
                    request_message_id=user_message.id,
                    exc=exc,
                )
                await db.commit()
            except Exception as persist_exc:
                await db.rollback()
                logger.exception(
                    "sync_terminal_failure_persist_failed",
                    run_id=str(run_id),
                    request_message_id=str(user_message.id),
                    error=str(persist_exc),
                )
            # Standardised 502 response (replaces the bespoke HTTPException
            # raised by Plan 003 — ExternalServiceError is mapped by the common
            # error handlers to the same envelope as NotFoundError).
            raise ExternalServiceError("rag-worker", detail=str(exc)) from exc

    answer_text = answer.get("answer", "")
    answer_metadata = dict(answer.get("metadata") or {})
    if trace.trace_id:
        answer_metadata["langfuse_trace_id"] = trace.trace_id
    raw_rich_response = answer.get("rich_response")
    rich_response = coerce_rich_response(
        raw_rich_response,
        strict=True,
    )

    assistant = ChatMessage(
        session_id=conversation_id,
        role="assistant",
        content=answer_text,
        sources=answer.get("sources", []),
        follow_up_questions=answer.get("follow_up_questions", []),
        rich_response=rich_response,
        response_metadata=answer_metadata or None,
        run_id=run_id,
        status="completed",
        request_message_id=user_message.id,
    )
    db.add(assistant)
    await bump_session_updated_at(db, conversation_id)
    await db.flush()
    await db.refresh(assistant, attribute_names=["created_at"])
    await _record_llm_kpi_event_if_marked(
        db,
        user=user,
        conversation_id=conversation_id,
        run_id=run_id,
        metadata=answer_metadata,
    )
    return serialize_message(assistant)


def _parse_sse_payload(chunk: str) -> tuple[str | None, dict | None]:
    return parse_sse_payload(chunk)


def _format_sse_frame(entry_id: str | None, event_type: str, data: Any) -> str:
    return format_sse_frame(entry_id, event_type, data)


def _build_streaming_response(
    conversation_id: UUID,
    content: str,
    question: str,
    request_message_id: UUID | None,
    *,
    user_role: str | None = None,
    user_id: str | None = None,
    retrieval_options: dict[str, Any] | None = None,
) -> StreamingResponse:
    return build_message_streaming_response(
        conversation_id,
        content,
        question,
        build_relay=build_stream_relay,
        dispatch_stream=dispatch_rag_query_stream,
        finalize_stream=_finalize_stream,
        request_message_id=request_message_id,
        user_role=user_role,
        user_id=user_id,
        retrieval_options=retrieval_options,
        uuid_factory=uuid4,
    )


# ── GET /messages/{conversation_id}/stream/{stream_id} ──


@router.get(
    "/{conversation_id}/stream/{stream_id}",
    response_model=None,
    response_class=StreamingResponse,
    summary="메시지 스트림 재연결",
    response_description="이전 SSE stream의 남은 이벤트",
    responses=_STREAMING_RESPONSES,
)
async def resume_stream(
    conversation_id: UUID,
    stream_id: UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """클라이언트 재연결 이후 이전 SSE stream을 이어받는다.

    `Last-Event-ID` 이후의 이벤트를 이어받는다.
    `rich_response` 이벤트는 POST 스트리밍 경로와 동일하게 V2 payload로
    정규화한 뒤 전달한다.

    Plan 009 D-3에 따라 ``Last-Event-ID``는 클라이언트가 마지막으로
    정상 수신한 entry를 뜻한다. 우리는 그 바로 다음부터 ``XREAD``해서
    중복 이벤트가 다시 내려가지 않게 한다.

    Plan 009 D-7에 따라 stream key가 만료되어 사라졌다면
    :class:`StreamGoneError`(HTTP 410)를 올려서, 같은 stream id를 무한
    재시도하지 말고 새 요청을 시작해야 함을 알린다.

    Plan 007 D-3에 따라 부모 conversation의 소유권 검사는 여기서도
    동일하게 적용한다. path param의 ``stream_id``가 ACL을 우회하게 두지 않는다.
    """
    await ensure_session_owned(conversation_id, db=db, user=user)

    stream_key = f"stream:{stream_id}"
    redis_client = get_redis_client()
    if not await redis_client.exists(stream_key):
        raise StreamGoneError(str(stream_id))

    last_id = parse_last_event_id(request.headers.get("last-event-id"))
    relay = build_stream_relay(stream_key)

    async def _gen() -> AsyncGenerator[str, None]:
        tracker = SseStreamTracker(SSE_ROUTE_MESSAGES_RESUME)
        stream_exc: BaseException | None = None
        try:
            try:
                async for chunk in relay.iter_sse(start_id=last_id):
                    entry_id, payload = _parse_sse_payload(chunk)
                    event_type = payload.get("type") if payload is not None else None
                    event_data = payload.get("data") if payload is not None else None
                    if event_type == "rich_response":
                        normalized_rich_response = normalize_rich_response_event(
                            event_data,
                        )
                        if normalized_rich_response is not None:
                            yield _format_sse_frame(
                                entry_id,
                                "rich_response",
                                normalized_rich_response,
                            )
                        else:
                            yield _format_sse_frame(
                                entry_id,
                                "error",
                                build_retryable_rich_response_error(),
                            )
                        continue
                    yield chunk
            finally:
                # Resume route does not own the stream lifecycle — only the
                # original POST does. We still wait briefly so that any
                # outstanding XREAD completes cleanly before the request
                # scope exits.
                await relay.wait_drained(timeout=settings.stream_timeout_sec + 5)
        except BaseException as exc:
            stream_exc = exc
            raise
        finally:
            tracker.finish(exc=stream_exc, relay=relay)

    return StreamingResponse(_gen(), media_type="text/event-stream")
