"""RAG proxy routes — dispatches to rag-worker via Celery.

These endpoints replace the old direct rag-api HTTP calls. Gateway
proxies /api/rag/* to chat-api, which dispatches to the worker layer.

Plan 009 migrates the streaming endpoints from Pub/Sub to Redis
Streams via :class:`app.services.stream_relay.StreamRelay`. Unlike
``/messages``, no DB persistence is performed here — the relay is
used purely as a wire-level transport.
"""

from __future__ import annotations

# FastAPI route dependencies intentionally use ``Depends(...)`` defaults.
# ruff: noqa: B008
import asyncio
from collections.abc import AsyncGenerator
from uuid import uuid4

from common.auth import CurrentUser
from common.errors import AppError
from common.logging import get_logger
from common.privacy import PrivateRequest, redact_pii
from common.token_usage import get_token_usage_total
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_rag_query_user
from app.config import settings
from app.database import get_db
from app.metrics import (
    SSE_ROUTE_RAG_STREAM,
    SSE_ROUTE_RAG_STREAM_ALT,
    SseStreamTracker,
    record_anonymous_chat_used,
)
from app.schemas.retrieval import (
    validate_raw_metadata_filters as _validate_raw_metadata_filters,
)
from app.schemas.retrieval import (
    validate_retrieval_business_metadata,
)
from app.services.model_status import ensure_chat_model_ready
from app.services.portal_admin import get_portal_admin
from app.services.redis_provider import get_redis_client
from app.services.stream_relay import StreamRelay, expire_stream
from app.telemetry import telemetry
from app.worker_client import (
    dispatch_rag_query,
    dispatch_rag_query_stream,
)

router = APIRouter()
logger = get_logger(__name__)
SERVER_CONTROLLED_SEARCH_FIELDS = frozenset(
    {"tenant_id", "search_active", "access_scope", "is_conversation", "conversation_id"}
)


class QueryRequest(PrivateRequest):
    question: str = Field(..., min_length=1, max_length=5000)
    session_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    stream: bool = Field(default=True)
    filters: dict | None = None
    retrieval_options: dict | None = None


def _validate_stateless_retrieval_options(options: dict | None) -> dict | None:
    if not options:
        return options

    mode = options.get("access_scope_mode")
    if mode not in {None, "role"}:
        raise AppError(
            "Stateless RAG queries cannot select a conversation search mode",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    metadata_filters = options.get("metadata_filters")
    validate_retrieval_business_metadata(options)
    if isinstance(metadata_filters, dict) and set(metadata_filters) & SERVER_CONTROLLED_SEARCH_FIELDS:
        raise AppError(
            "Stateless RAG queries cannot override server-controlled search filters",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    return options


def _record_anonymous_rag_use(
    user: CurrentUser,
    *,
    route: str,
    session_id: str | None,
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


def _stream_query(
    *,
    question: str,
    session_id: str | None,
    top_k: int,
    filters: dict | None,
    retrieval_options: dict | None,
    user_role: str | None = None,
    user_id: str | None = None,
    run_id: str | None = None,
    sse_route: str = SSE_ROUTE_RAG_STREAM,
) -> StreamingResponse:
    """Build a Plan-009 SSE response for an ad-hoc RAG query.

    Mirrors ``app.api.routes.messages._build_streaming_response`` but
    skips DB persistence — ``/rag/query`` is a stateless proxy that
    does not own a ``ChatSession``.
    """
    stream_id = uuid4()
    stream_key = f"stream:{stream_id}"
    redis_client = get_redis_client()
    relay = StreamRelay(redis_client, stream_key=stream_key)

    async def _gen() -> AsyncGenerator[str, None]:
        tracker = SseStreamTracker(sse_route)
        stream_exc: BaseException | None = None
        try:
            relay.set_on_send(tracker.observe_entry)
            # Plan 009 D-2: spawn fetcher BEFORE dispatch.
            relay.start(start_id="0-0")
            with telemetry.start_trace(
                name="chat_api.rag.stream_dispatch",
                user_id=user_id,
                session_id=session_id,
                metadata={
                    "stream_id": str(stream_id),
                    "run_id": run_id,
                    "top_k": top_k,
                    "has_filters": filters is not None,
                    "tenant_id": settings.tenant_id,
                },
                input_payload={"question": question, "stream": True},
            ) as trace:
                dispatch_rag_query_stream(
                    question=question,
                    session_id=session_id,
                    stream_id=str(stream_id),
                    top_k=top_k,
                    filters=filters,
                    retrieval_options=retrieval_options,
                    user_role=user_role,
                    trace_context={
                        **trace.context(),
                        "stream_id": str(stream_id),
                        "run_id": run_id,
                        "tenant_id": settings.tenant_id,
                    },
                    token_save=True,
                )
            try:
                async for chunk in relay.iter_sse(start_id="0-0"):
                    yield chunk
            finally:
                await relay.wait_drained(timeout=settings.stream_timeout_sec + 5)
                try:
                    await expire_stream(redis_client, stream_key)
                except Exception:
                    pass
        except BaseException as exc:
            stream_exc = exc
            raise
        finally:
            tracker.finish(exc=stream_exc, relay=relay)

    return StreamingResponse(_gen(), media_type="text/event-stream")


async def check_token(db: AsyncSession) -> bool:
    total_tokens = await get_token_usage_total(db, days_count=settings.days_count)
    return total_tokens < settings.limit_value


@router.post("/query")
async def rag_query(
    body: QueryRequest,
    user: CurrentUser = Depends(get_rag_query_user),
    db: AsyncSession = Depends(get_db),
    portal_admin: bool = Depends(get_portal_admin),
):
    """RAG 질의응답 — rag-worker에 태스크 디스패치"""
    ensure_chat_model_ready()
    retrieval_options = _validate_stateless_retrieval_options(body.retrieval_options)
    _validate_raw_metadata_filters(body.filters)
    run_id = str(uuid4())
    _record_anonymous_rag_use(
        user,
        route="POST /rag/query",
        session_id=body.session_id,
        stream=body.stream,
        run_id=run_id,
    )

    if not await check_token(db):
        raise AppError("Token limit exceeded", status_code=status.HTTP_413_CONTENT_TOO_LARGE)

    if body.stream:
        return _stream_query(
            question=body.question,
            session_id=body.session_id,
            top_k=body.top_k,
            filters=body.filters,
            retrieval_options=retrieval_options,
            user_role="admin" if portal_admin else user.role,
            user_id=user.user_id,
            run_id=run_id,
        )

    with telemetry.start_trace(
        name="chat_api.rag.sync_query",
        user_id=user.user_id,
        session_id=body.session_id,
        metadata={
            "top_k": body.top_k,
            "stream": False,
            "has_filters": body.filters is not None,
            "tenant_id": settings.tenant_id,
            "run_id": run_id,
        },
        input_payload={"question": body.question},
    ) as trace:
        result = dispatch_rag_query(
            question=body.question,
            session_id=body.session_id,
            top_k=body.top_k,
            filters=body.filters,
            retrieval_options=retrieval_options,
            user_role="admin" if portal_admin else user.role,
            trace_context={
                **trace.context(),
                "tenant_id": settings.tenant_id,
                "run_id": run_id,
            },
            token_save=True,
        )
        try:
            answer = await asyncio.to_thread(result.get, timeout=120)
            trace.add_event("rag_query_completed", metadata={"status": "ok"})
        except Exception as exc:
            trace.add_event(
                "rag_query_failed",
                metadata={"error_type": type(exc).__name__, "error": str(exc)},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"RAG worker error: {exc}",
            ) from exc

    return redact_pii(answer)


@router.post("/query/stream")
async def rag_query_stream(
    body: QueryRequest,
    user: CurrentUser = Depends(get_rag_query_user),
    db: AsyncSession = Depends(get_db),
    portal_admin: bool = Depends(get_portal_admin),
):
    """RAG 스트리밍 전용 엔드포인트"""
    ensure_chat_model_ready()
    retrieval_options = _validate_stateless_retrieval_options(body.retrieval_options)
    _validate_raw_metadata_filters(body.filters)
    run_id = str(uuid4())
    _record_anonymous_rag_use(
        user,
        route="POST /rag/query/stream",
        session_id=body.session_id,
        stream=True,
        run_id=run_id,
    )

    if not await check_token(db):
        raise AppError("Token limit exceeded", status_code=status.HTTP_413_CONTENT_TOO_LARGE)

    return _stream_query(
        question=body.question,
        session_id=body.session_id,
        top_k=body.top_k,
        filters=body.filters,
        retrieval_options=retrieval_options,
        user_role="admin" if portal_admin else user.role,
        sse_route=SSE_ROUTE_RAG_STREAM_ALT,
        user_id=user.user_id,
        run_id=run_id,
    )


# Plan 013 removed ``POST /rag/search``. The hybrid-search worker task
# (``app.tasks.search``) was deleted together with the search-engine
# container, and the chat-api proxy therefore has nothing to dispatch
# to. A new ``/rag/search`` will come back in the Hybrid-Search plan
# (post-013) once retrieval acquires a sparse index path that lives
# inside the worker itself.
