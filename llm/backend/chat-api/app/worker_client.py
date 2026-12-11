"""Celery client for dispatching tasks to rag-worker.

This module is used by the API layer to send tasks to the worker
and (legacy) subscribe to Redis Pub/Sub channels for streaming
results. Plan 009 migrates the production streaming path to Redis
Streams via :mod:`app.services.stream_relay`; ``subscribe_stream`` is
kept here for the ``ping_stream`` smoke-test route only (D-9) and is
flagged with :class:`DeprecationWarning` for any other caller.
"""

from __future__ import annotations

import asyncio
import json
import warnings
from collections.abc import AsyncGenerator
from typing import Any

import redis.asyncio as aioredis
from celery import Celery, chain
from celery.result import AsyncResult
from common.privacy import redact_pii

from app.config import settings

celery_client = Celery(
    "chat-api-client",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_client.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
)


def dispatch_ping(payload: dict | None = None) -> AsyncResult:
    """Dispatch a lightweight ping to rag-worker (no external deps)."""
    return celery_client.send_task(
        "rag.ping",
        kwargs={"payload": payload},
        queue=settings.rag_queue_name,
    )


def dispatch_ping_stream(payload: dict | None = None) -> AsyncResult:
    """Dispatch a streaming ping that also publishes to Redis Pub/Sub."""
    return celery_client.send_task(
        "rag.ping_stream",
        kwargs={"payload": payload},
        queue=settings.rag_queue_name,
    )


def dispatch_ingest_documents_serial(file_entries: list[dict], *, task_id: str | None = None) -> AsyncResult:
    """Dispatch uploaded documents to ingest-worker in the given order.

    ``ingest.batch_process`` fans out subtasks and can run files in parallel
    when worker concurrency is greater than one. User conversation uploads
    should be easier to audit, so multiple files are sent as a Celery chain.
    """
    if not file_entries:
        raise ValueError("file_entries must not be empty")

    signatures = [
        celery_client.signature(
            "ingest.process_document",
            kwargs=entry,
            queue=settings.ingest_queue_name,
            immutable=True,
        )
        for entry in file_entries
    ]
    apply_options: dict[str, Any] = {"queue": settings.ingest_queue_name}
    if task_id is not None:
        apply_options["task_id"] = task_id
    if len(signatures) == 1:
        return signatures[0].apply_async(**apply_options)
    return chain(*signatures).apply_async(**apply_options)


def dispatch_delete_conversation_file(
    *,
    document_id: str,
    conversation_id: str,
    user_id: str | None,
) -> AsyncResult:
    """Dispatch physical cleanup for a user-uploaded conversation document."""
    return celery_client.send_task(
        "ingest.delete_user_document",
        kwargs={
            "document_id": document_id,
            "conversation_id": conversation_id,
            "user_id": user_id,
        },
        queue=settings.ingest_queue_name,
    )


def dispatch_delete_conversation_files(
    *,
    conversation_id: str,
    user_id: str,
) -> AsyncResult:
    """Dispatch cleanup for all user-uploaded documents in one conversation."""
    return celery_client.send_task(
        "ingest.delete_user_conversation_documents",
        kwargs={
            "conversation_id": conversation_id,
            "user_id": user_id,
        },
        queue=settings.ingest_queue_name,
    )


def get_ingest_job_status(job_id: str) -> dict:
    """Return the minimal public status for a user-upload ingest task."""
    result = AsyncResult(job_id, app=celery_client)
    progress = get_ingest_task_progress(job_id)
    public_status = _public_ingest_status(result.status)

    response: dict[str, Any] = {
        "job_id": job_id,
        "status": public_status,
        "progress": None,
        "message": None,
    }
    if progress:
        response["status"] = progress.get("status") or response["status"]
        response["progress"] = _coerce_int(progress.get("progress"))
        response["message"] = progress.get("message")

    if result.ready():
        if result.successful():
            response["status"] = "completed"
            response["progress"] = 100
            response["result"] = result.result
        else:
            response["status"] = "failed"
            response["progress"] = response["progress"] if response["progress"] is not None else -1
            response["error"] = str(result.result)
    return response


def get_ingest_task_progress(task_id: str) -> dict | None:
    """Read ingest-worker progress written to ``task:progress:{task_id}``."""
    import redis as sync_redis

    r = sync_redis.Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        data = r.hgetall(f"task:progress:{task_id}")
    finally:
        r.close()
    return data or None


def _public_ingest_status(status: str | None) -> str:
    normalized = (status or "UNKNOWN").upper()
    if normalized == "SUCCESS":
        return "completed"
    if normalized in {"FAILURE", "REVOKED"}:
        return "failed"
    if normalized in {"STARTED", "RETRY"}:
        return "processing"
    if normalized == "PENDING":
        return "queued"
    return normalized.lower()


def _coerce_int(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def dispatch_rag_query(
    *,
    question: str,
    session_id: str | None = None,
    request_message_id: str | None = None,
    run_id: str | None = None,
    top_k: int = 5,
    filters: dict | None = None,
    retrieval_options: dict | None = None,
    user_role: str | None = None,
    trace_context: dict[str, Any] | None = None,
    token_save: bool | None = False,
) -> AsyncResult:
    """Dispatch a synchronous RAG query task and return the AsyncResult handle.

    ``run_id`` is minted by chat-api for the same correlation surface as
    streaming requests. The sync path still stores the assistant row in
    chat-api, but forwarding the id lets rag-worker/Langfuse attach the
    same execution identifier to its trace metadata.
    """
    return celery_client.send_task(
        "rag.query",
        kwargs=redact_pii({
            "question": question,
            "session_id": session_id,
            "request_message_id": request_message_id,
            "run_id": run_id,
            "top_k": top_k,
            "filters": filters,
            "retrieval_options": retrieval_options,
            "user_role": user_role,
            "trace_context": trace_context,
            "token_save": token_save,
        }),
        queue=settings.rag_queue_name,
    )


def dispatch_rag_query_stream(
    *,
    question: str,
    session_id: str | None = None,
    request_message_id: str | None = None,
    stream_id: str | None = None,
    run_id: str | None = None,
    top_k: int = 5,
    filters: dict | None = None,
    retrieval_options: dict | None = None,
    user_role: str | None = None,
    trace_context: dict[str, Any] | None = None,
    token_save: bool | None = False,
) -> AsyncResult:
    """Dispatch a streaming RAG query task and return the AsyncResult handle.

    Plan 009 D-2: ``stream_id`` is generated by chat-api *before* this
    call so that the SSE relay can ``XREAD BLOCK`` on
    ``stream:{stream_id}`` ahead of the worker's first ``XADD``,
    eliminating the Pub/Sub race documented as Plan 001 Issue #2.

    Plan 019 (B-4): ``run_id`` is the per-execution UUID minted by
    chat-api before dispatch. The worker uses it as the idempotency
    key when persisting the terminal assistant row (``INSERT ... ON
    CONFLICT (run_id) DO NOTHING``). It is durable across retries —
    same dispatch, same ``run_id`` — whereas ``stream_id`` is the
    transient Redis Streams key and TTLs out after a few minutes.
    Anonymous / legacy callers that omit ``run_id`` opt out of
    worker-side persistence (the worker falls back to the pre-019
    behaviour where chat-api owns the assistant row).

    When ``stream_id`` is omitted (legacy callers) the worker falls
    back to ``self.request.id`` which preserves the pre-Plan-009
    behaviour but reintroduces the race window — new code SHOULD pass
    ``stream_id``.
    """
    return celery_client.send_task(
        "rag.query_stream",
        kwargs=redact_pii({
            "question": question,
            "session_id": session_id,
            "request_message_id": request_message_id,
            "stream_id": stream_id,
            "run_id": run_id,
            "top_k": top_k,
            "filters": filters,
            "retrieval_options": retrieval_options,
            "user_role": user_role,
            "trace_context": trace_context,
            "token_save": token_save,
        }),
        queue=settings.rag_queue_name,
    )


def dispatch_rag_cleanup_session(session_id: str) -> AsyncResult:
    """Plan 017 — fire-and-forget cleanup of a conversation's checkpoint.

    Called by the ``DELETE /conversations/{cid}`` route after the
    database row has been removed. rag-worker's ``rag.cleanup_session``
    task resolves the shared Redis checkpointer and ``delete_thread``s
    every key under ``rag:ckpt:{session_id}:*``.

    The caller SHOULD use :meth:`AsyncResult.forget` or simply discard
    the handle — we never await the result on the chat-api side so a
    broken broker never blocks the DELETE response. The route wraps
    this call in ``try/except`` for the same reason.
    """
    return celery_client.send_task(
        "rag.cleanup_session",
        kwargs={"session_id": session_id},
        queue=settings.rag_queue_name,
    )


async def subscribe_stream(task_id: str) -> AsyncGenerator[dict, None]:
    """Subscribe to the Redis Pub/Sub channel for a streaming task.

    .. deprecated:: Plan 009
        Production streaming now uses Redis Streams via
        :class:`app.services.stream_relay.StreamRelay` which is
        race-free and supports resume. ``subscribe_stream`` is retained
        only for the ``ping_stream`` smoke-test route (Plan 009 D-9 —
        the race is intentionally preserved there as a regression
        check). New callers SHOULD use ``StreamRelay`` instead.

    Yields parsed event dicts ``{"type": ..., "data": ...}`` until a
    ``done`` or ``error`` event is received, or the timeout expires.
    """
    warnings.warn(
        "subscribe_stream is deprecated; use app.services.stream_relay.StreamRelay for new code (Plan 009 D-9).",
        DeprecationWarning,
        stacklevel=2,
    )
    channel_name = f"stream:{task_id}"
    r = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)
    pubsub = r.pubsub()

    try:
        await pubsub.subscribe(channel_name)
        deadline = asyncio.get_event_loop().time() + settings.stream_timeout_sec

        while asyncio.get_event_loop().time() < deadline:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message is None:
                continue
            if message["type"] != "message":
                continue

            try:
                event = json.loads(message["data"])
            except (json.JSONDecodeError, TypeError):
                continue

            yield event

            if event.get("type") in ("done", "error"):
                break
        else:
            yield {"type": "error", "data": "Stream timeout exceeded"}
            yield {"type": "done", "data": None}
    finally:
        await pubsub.unsubscribe(channel_name)
        await pubsub.aclose()
        await r.aclose()
