"""Persistence helpers for message send flows."""

from __future__ import annotations

from uuid import UUID

from common.privacy import redact_pii
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import ChatMessage, ChatSession


def classify_terminal_error(exc: BaseException) -> tuple[str, str, str]:
    """Classify the remote sync failure without guessing an unavailable stage."""
    name = type(exc).__name__.lower()
    message = str(exc).lower()
    combined = f"{type(exc).__module__.lower()} {message}"
    provider = "unknown"
    for hint, candidate in (
        ("qdrant", "qdrant"),
        ("rerank", "reranker"),
        ("embedding", "embedding"),
        ("embedder", "embedding"),
        ("openai", "llm"),
        ("vllm", "llm"),
        ("redis", "redis"),
        ("database", "database"),
    ):
        if hint in combined:
            provider = candidate
            break

    if "timeout" in name or "timeout" in message or "timed out" in message:
        code = "timeout"
    elif "ratelimit" in name or "rate_limit" in message or "429" in message:
        code = "rate_limit"
    elif "authentication" in name or "apikey" in name or "401" in message:
        code = "auth"
    elif "connection" in name or "connect" in message or "unreachable" in message:
        code = "unavailable"
    elif "decode" in name or "invalid response" in message or "malformed" in message:
        code = "invalid_response"
    else:
        code = "unknown"
    return provider, code, "unknown"


async def bump_session_updated_at(
    db: AsyncSession,
    conversation_id: UUID,
) -> None:
    """Bump ``chat_sessions.updated_at`` for list ordering."""
    await db.execute(
        update(ChatSession).where(ChatSession.id == conversation_id).values(updated_at=func.now()),
    )


async def insert_user_message(
    db: AsyncSession,
    conversation_id: UUID,
    content: str,
    selected_action: dict | None = None,
    files: list[dict] | None = None,
) -> ChatMessage:
    metadata = {"selected_action": selected_action} if selected_action is not None else None
    msg = ChatMessage(
        session_id=conversation_id,
        role="user",
        content=redact_pii(content),
        response_metadata=redact_pii(metadata),
        files=redact_pii(files or None),
    )
    db.add(msg)
    await db.flush()
    await db.refresh(msg, attribute_names=["created_at"])
    return msg


async def insert_assistant_message(
    db: AsyncSession,
    conversation_id: UUID,
    *,
    content: str,
    sources: list | None = None,
    follow_up_questions: list[str] | None = None,
    metadata: dict | None = None,
) -> ChatMessage:
    assistant = ChatMessage(
        session_id=conversation_id,
        role="assistant",
        content=redact_pii(content),
        sources=redact_pii(sources or []),
        follow_up_questions=redact_pii(follow_up_questions or []),
        response_metadata=redact_pii(metadata),
    )
    db.add(assistant)
    await bump_session_updated_at(db, conversation_id)
    await db.flush()
    await db.refresh(assistant, attribute_names=["created_at"])
    return assistant


async def insert_failed_assistant_message(
    db: AsyncSession,
    conversation_id: UUID,
    *,
    run_id: UUID,
    request_message_id: UUID,
    exc: BaseException,
) -> ChatMessage:
    provider, code, stage = classify_terminal_error(exc)
    assistant = ChatMessage(
        session_id=conversation_id,
        role="assistant",
        content="",
        sources=[],
        follow_up_questions=[],
        response_metadata={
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
            "model_version": "unknown",
            "prompt_version": None,
            "rag_workflow_version": "unknown",
            "tenant_id": settings.tenant_id,
            "organization_code": settings.tenant_id,
            "error": redact_pii(str(exc)),
        },
        run_id=run_id,
        status="failed",
        request_message_id=request_message_id,
        error_provider=provider,
        error_code=code,
        error_stage=stage,
    )
    db.add(assistant)
    await bump_session_updated_at(db, conversation_id)
    await db.flush()
    return assistant
