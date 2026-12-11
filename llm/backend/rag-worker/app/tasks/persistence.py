"""Worker-side persistence helpers (Plan 019 B-4).

Encapsulates the single transaction that ``process_query_stream``
runs whenever it terminates — success OR final-attempt failure. Two
operations happen atomically:

  1. ``INSERT chat_messages(role='assistant', run_id=..., status=...,
     ...)`` with ``ON CONFLICT (run_id) DO NOTHING`` so that a Celery
     re-delivery of the same task (same ``run_id``) is a no-op.
  2. ``UPDATE chat_sessions SET updated_at = NOW() WHERE id = ?`` so
     the conversations list re-orders without waiting for chat-api.

Keeping both writes in one transaction (single ``session_scope``)
trades a marginal amount of lock time on ``chat_sessions`` for a
strict invariant: either the assistant row AND the bumped timestamp
land together, or neither does.

Failure classification (Plan 019 §B-4):

  * ``error_code`` — coarse category. Today: ``llm_timeout``,
    ``llm_unavailable``, ``retrieval_failed``, ``unknown``.
  * ``error_stage`` — which DAG node was running when the exception
    bubbled up; ``unknown`` if we can't tell. Useful for ops triage.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal, TypedDict

from common.kpi_events import infer_kpi_event_type
from common.logging import get_logger
from common.privacy import redact_pii
from sqlalchemy import func, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.config import settings
from app.database import session_scope
from app.models import ChatMessage, ChatSession

logger = get_logger(__name__)


class ClassifiedError(TypedDict):
    provider: Literal[
        "llm",
        "embedding",
        "qdrant",
        "reranker",
        "sguard",
        "redis",
        "database",
        "unknown",
    ]
    code: Literal[
        "timeout",
        "rate_limit",
        "auth",
        "unavailable",
        "invalid_response",
        "unknown",
    ]
    stage: str


def _coerce_run_id(run_id: str | None) -> uuid.UUID | None:
    if run_id is None:
        return None
    try:
        return uuid.UUID(run_id)
    except (ValueError, TypeError):
        # Defensive: a malformed run_id should never reach the worker
        # (chat-api always mints a UUID4) but if it does we degrade
        # to the legacy "no idempotency" path rather than crash.
        logger.warning("invalid_run_id_skipping_persist", run_id=run_id)
        return None


def _coerce_session_id(session_id: str | None) -> uuid.UUID | None:
    if session_id is None:
        return None
    try:
        return uuid.UUID(session_id)
    except (ValueError, TypeError):
        return None


def _coerce_request_message_id(request_message_id: str | None) -> uuid.UUID | None:
    if request_message_id is None:
        return None
    try:
        return uuid.UUID(request_message_id)
    except (ValueError, TypeError):
        logger.warning(
            "invalid_request_message_id_skipping_link",
            request_message_id=request_message_id,
        )
        return None


def persist_completed_assistant(
    *,
    run_id: str | None,
    session_id: str | None,
    content: str,
    sources: list[dict] | None,
    follow_up_questions: list[str] | None,
    metadata: dict | None,
    request_message_id: str | None = None,
    rich_response: dict | None = None,
) -> uuid.UUID | None:
    """Persist a successful assistant row + bump session.updated_at.

    Returns the inserted message id on a cold call, or None if the
    unique index on ``run_id`` short-circuited the INSERT (re-delivery
    of the same task).

    No-op (returns None) when ``run_id`` or ``session_id`` are
    missing — that combination signals a legacy caller that wants
    chat-api to keep owning persistence (pre-Plan-019 behaviour).
    """
    rid = _coerce_run_id(run_id)
    sid = _coerce_session_id(session_id)
    request_id = _coerce_request_message_id(request_message_id)
    if rid is None or sid is None:
        logger.debug(
            "persist_skipped_missing_ids",
            run_id=run_id,
            session_id=session_id,
        )
        return None

    return _persist_terminal(
        run_id=rid,
        session_id=sid,
        request_message_id=request_id,
        status="completed",
        content=content,
        sources=sources or [],
        follow_up_questions=follow_up_questions or [],
        response_metadata=metadata,
        rich_response=rich_response,
        error_provider=None,
        error_code=None,
        error_stage=None,
    )


def persist_failed_assistant(
    *,
    run_id: str | None,
    session_id: str | None,
    error_message: str,
    error_code: str,
    error_stage: str,
    request_message_id: str | None = None,
    error_provider: str = "unknown",
    metadata: dict | None = None,
) -> bool:
    """Persist a terminally-failed assistant row + bump session.updated_at.

    Called from the ``except`` branch of ``process_query_stream`` only
    on the *last* attempt (intermediate retries leave the DB
    untouched — Plan 013 retry safety still applies). The row stores
    an empty ``content`` plus the failure classification so the UI
    can render a "retry?" affordance instead of a blank bubble.
    """
    rid = _coerce_run_id(run_id)
    sid = _coerce_session_id(session_id)
    request_id = _coerce_request_message_id(request_message_id)
    if rid is None or sid is None:
        logger.debug(
            "persist_failure_skipped_missing_ids",
            run_id=run_id,
            session_id=session_id,
        )
        return False

    payload_metadata: dict[str, Any] = dict(metadata or {})
    failure_quality_metadata = {
        "quality_schema_version": 1,
        "retrieval_executed": False,
        "retrieval_empty": False,
        "hit_count": 0,
        "source_count": 0,
        "is_fallback": False,
        "is_blocked": False,
        "answer_empty": True,
        "rewrite_count": 0,
        "regenerate_count": 0,
        "model_version": settings.openai_chat_model,
        "prompt_version": settings.prompt_version,
        "rag_workflow_version": settings.rag_workflow_version,
        "tenant_id": settings.tenant_id,
        "organization_code": settings.tenant_id,
    }
    for key, value in failure_quality_metadata.items():
        payload_metadata.setdefault(key, value)
    # Mirror the pre-Plan-019 chat-api behaviour: stash the human
    # error message under ``metadata.error`` so the existing UI
    # rendering path (Plan 005 D-3) keeps working unchanged.
    payload_metadata["error"] = error_message
    return (
        _persist_terminal(
            run_id=rid,
            session_id=sid,
            request_message_id=request_id,
            status="failed",
            content="",
            sources=[],
            follow_up_questions=[],
            response_metadata=payload_metadata,
            rich_response=None,
            error_provider=error_provider,
            error_code=error_code,
            error_stage=error_stage,
        )
        is not None
    )


def _persist_terminal(
    *,
    run_id: uuid.UUID,
    session_id: uuid.UUID,
    request_message_id: uuid.UUID | None,
    status: str,
    content: str,
    sources: list[dict],
    follow_up_questions: list[str],
    response_metadata: dict | None,
    rich_response: dict | None,
    error_provider: str | None,
    error_code: str | None,
    error_stage: str | None,
) -> uuid.UUID | None:
    """Single-transaction INSERT (idempotent on run_id) + session bump.

    ``ON CONFLICT (run_id) DO NOTHING`` requires a matching unique index.
    Alembic revision ``c2e3f4a5b6c7`` creates a *partial* unique index
    ``uq_chat_messages_run_id`` on ``(run_id) WHERE run_id IS NOT NULL``.
    PostgreSQL index inference must repeat that predicate via
    ``index_where`` or the engine raises *no unique constraint matching
    ON CONFLICT*.
    """
    stmt = (
        pg_insert(ChatMessage)
        .values(
            session_id=session_id,
            request_message_id=request_message_id,
            role="assistant",
            content=redact_pii(content),
            sources=redact_pii(sources),
            follow_up_questions=redact_pii(follow_up_questions),
            response_metadata=redact_pii(response_metadata),
            rich_response=redact_pii(rich_response),
            run_id=run_id,
            status=status,
            error_provider=error_provider,
            error_code=error_code,
            error_stage=error_stage,
        )
        .on_conflict_do_nothing(
            index_elements=["run_id"],
            index_where=text("run_id IS NOT NULL"),
        )
        .returning(ChatMessage.id)
    )

    with session_scope() as s:
        inserted_id = s.execute(stmt).scalar_one_or_none()
        # Bump session.updated_at unconditionally — even when the
        # INSERT short-circuited we want the conversations list to
        # surface this turn (the no-op case implies the same row
        # was already persisted by an earlier attempt, but the
        # bump there might have been lost to a crash).
        s.execute(
            update(ChatSession).where(ChatSession.id == session_id).values(updated_at=func.now()),
        )
        if inserted_id is not None and status == "completed":
            _record_llm_kpi_event_if_marked(
                s,
                run_id=run_id,
                session_id=session_id,
                metadata=response_metadata,
            )

    if inserted_id is None:
        logger.info(
            "assistant_persist_idempotent_noop",
            run_id=str(run_id),
            session_id=str(session_id),
        )
        return None

    logger.info(
        "assistant_persisted",
        run_id=str(run_id),
        session_id=str(session_id),
        message_id=str(inserted_id),
        status=status,
    )
    return inserted_id


def _record_llm_kpi_event_if_marked(
    session,
    *,
    run_id: uuid.UUID,
    session_id: uuid.UUID,
    metadata: dict | None,
) -> None:
    try:
        event_type = infer_kpi_event_type(metadata)
        if event_type is None:
            return
        event_key = f"{event_type}:{run_id}"
        with session.begin_nested():
            session.execute(
                text(
                    """
                    INSERT INTO admin.kpi_events (
                        event_type,
                        event_key,
                        user_id,
                        subject_type,
                        subject_id,
                        metadata,
                        occurred_at
                    ) VALUES (
                        :event_type,
                        :event_key,
                        NULL,
                        'chat_session',
                        :subject_id,
                        CAST(:metadata AS JSONB),
                        NOW()
                    )
                    ON CONFLICT (event_key) WHERE event_key IS NOT NULL DO UPDATE SET
                        event_type = EXCLUDED.event_type
                    """
                ),
                {
                    "event_type": event_type,
                    "event_key": event_key,
                    "subject_id": str(session_id),
                    "metadata": json.dumps(
                        {
                            "run_id": str(run_id),
                            "session_id": str(session_id),
                            "langfuse_trace_id": (metadata or {}).get("langfuse_trace_id"),
                            "intent": (metadata or {}).get("intent"),
                            "category": (metadata or {}).get("category"),
                            "kpi_event_type": (metadata or {}).get("kpi_event_type"),
                            "kpi_intent": (metadata or {}).get("kpi_intent"),
                        },
                        ensure_ascii=False,
                    ),
                },
            )
    except Exception as exc:
        logger.warning(
            "kpi_event_record_failed",
            error=str(exc),
            session_id=str(session_id),
            run_id=str(run_id),
        )


# ── Error classification ────────────────────────────────


def classify_error(exc: BaseException) -> ClassifiedError:
    """Return provider-aware terminal error classification.

    The classifier is intentionally conservative — when in doubt we
    return ``("unknown", "unknown")`` rather than guess a category
    that would mislead ops. Adding new categories is cheap and does
    not require a schema change (the column is just ``String(50)``).

    Stage detection walks the exception's traceback for the topmost
    frame that lives inside :mod:`app.graphs` or :mod:`app.providers`
    so the recorded stage maps to a node name visible in the
    LangGraph DAG. Falls back to ``"unknown"`` if the exception was
    raised outside the expected packages.
    """
    stage = _detect_stage(exc) or "unknown"
    provider = _detect_provider(exc, stage)
    code = _detect_code(exc)
    return {"provider": provider, "code": code, "stage": stage}


def _detect_provider(exc: BaseException, stage: str) -> str:
    stage_lower = stage.lower()
    stage_providers = {
        "embed": "embedding",
        "retrieve": "qdrant",
        "rerank": "reranker",
        "input_guard": "sguard",
        "guard_block": "sguard",
    }
    for hint, provider in stage_providers.items():
        if hint in stage_lower:
            return provider
    if any(hint in stage_lower for hint in ("generate", "hallucination", "fallback")):
        return "llm"

    module = type(exc).__module__.lower()
    message = str(exc).lower()
    combined = f"{module} {message}"
    provider_hints = (
        ("qdrant", "qdrant"),
        ("rerank", "reranker"),
        ("sguard", "sguard"),
        ("jailbreak", "sguard"),
        ("redis", "redis"),
        ("sqlalchemy", "database"),
        ("psycopg", "database"),
        ("asyncpg", "database"),
        ("embedding", "embedding"),
        ("embedder", "embedding"),
        ("openai", "llm"),
        ("vllm", "llm"),
    )
    for hint, provider in provider_hints:
        if hint in combined:
            return provider
    return "unknown"


def _detect_code(exc: BaseException) -> str:
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    status_code = getattr(getattr(exc, "response", None), "status_code", None)
    if "timeout" in name or "timeout" in message or "timed out" in message:
        return "timeout"
    if "ratelimit" in name or "rate_limit" in message or status_code == 429:
        return "rate_limit"
    if "authentication" in name or "apikey" in name or status_code in {401, 403}:
        return "auth"
    if "connection" in name or "connect" in message or "unreachable" in message or status_code in {502, 503, 504}:
        return "unavailable"
    if "json" in name or "decode" in name or "invalid response" in message or "malformed" in message:
        return "invalid_response"
    return "unknown"


def _detect_stage(exc: BaseException) -> str | None:
    """Walk ``exc.__traceback__`` and return the topmost graph-node name.

    Heuristic: any frame whose module path contains ``app.graphs`` or
    ``app.providers`` is treated as "the failing stage" and the
    frame's function name is returned. This keeps the classifier
    decoupled from any specific node registry.
    """
    tb = exc.__traceback__
    candidate: str | None = None
    while tb is not None:
        frame = tb.tb_frame
        modname = frame.f_globals.get("__name__", "")
        if modname.startswith(("app.graphs", "app.providers")):
            candidate = frame.f_code.co_name
        tb = tb.tb_next
    return candidate
