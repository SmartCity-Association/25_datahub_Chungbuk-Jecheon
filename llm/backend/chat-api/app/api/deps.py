"""Authentication / authorisation dependencies.

Plan 007 D-4: centralise auth so that:
  * 401 responses use the standard ErrorResponse envelope (Plan 003)
  * Ownership checks live next to the auth code that validates them
  * The ``auth_enabled=False`` escape hatch (D-11) short-circuits before
    any token decoding happens — useful for local dev / fast prototyping

The module exposes three things to route handlers:
  - ``get_current_user``      — extracts CurrentUser from the Bearer token
  - ``ensure_session_owned``  — 404 if cid is missing OR not owned (D-3)
  - ``ensure_message_owned``  — same, but for chat_messages.id via JOIN
"""

from __future__ import annotations

import uuid
from hmac import compare_digest
from uuid import UUID

from common.auth import CurrentUser, decode_token
from common.errors import AuthenticationError, NotFoundError
from common.logging import get_logger
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import ChatMessage, ChatSession

logger = get_logger(__name__)


# ── Sentinel user (D-11) ────────────────────────────────
# Stable UUID so that all sessions/feedbacks created with auth disabled
# share the same dev-user identity, allowing soft regression checks.
_DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
_DEV_USER = CurrentUser(user_id=str(_DEV_USER_ID), role="user")


_bearer = HTTPBearer(auto_error=False)


# ── get_current_user ────────────────────────────────────


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    """Resolve the caller's identity from the Bearer JWT.

    Behaviour matrix:
      * ``settings.auth_enabled is False`` → return the sentinel dev-user
        without inspecting the token (D-11).
      * Missing Authorization header → ``AuthenticationError`` (401, standard
        envelope).
      * Invalid / expired token → ``AuthenticationError`` (401).
      * Valid token → ``CurrentUser(user_id, role)`` extracted from the JWT
        payload (``sub`` and ``role`` claims, see ``common.auth``).

    Production deployments MUST keep ``AUTH_ENABLED=true``. When the flag is
    flipped we emit a single warning per request so operators notice misuse.
    """
    if not settings.auth_enabled:
        logger.warning("auth_disabled_request", note="serving as sentinel dev-user")
        return _DEV_USER

    if credentials is None:
        raise AuthenticationError("Missing authorization header")

    try:
        payload = decode_token(
            credentials.credentials,
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
    except JWTError as exc:
        raise AuthenticationError("Invalid or expired token") from exc
    except Exception as exc:
        # decode_token raises HTTPException internally; treat anything other
        # than JWTError as an opaque auth failure to keep the envelope clean.
        raise AuthenticationError("Invalid or expired token") from exc

    requests_admin_access = (
        payload.principal_type == "admin" or payload.is_admin or payload.role in {"admin", "super_admin"}
    )
    if requests_admin_access and (
        payload.principal_type != "admin"
        or not payload.is_admin
        or payload.role not in {"admin", "super_admin"}
        or not payload.admin_id
        or payload.tenant_id != settings.tenant_id
    ):
        raise AuthenticationError("Invalid administrator token")

    return CurrentUser(
        user_id=payload.sub,
        role=payload.role,
        admin_id=payload.admin_id,
        is_admin=payload.is_admin,
        principal_type=payload.principal_type,
        tenant_id=payload.tenant_id,
    )


def _configured_rag_query_api_keys() -> tuple[str, ...]:
    return tuple(key.strip() for key in settings.rag_query_api_keys.split(",") if key.strip())


async def get_rag_query_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> CurrentUser:
    """Resolve a public RAG caller using either UI JWT or server API key."""
    if credentials is not None or not settings.auth_enabled:
        return await get_current_user(credentials)

    if x_api_key is None:
        raise AuthenticationError("Missing authorization header or API key")

    for configured_key in _configured_rag_query_api_keys():
        if compare_digest(x_api_key, configured_key):
            return CurrentUser(user_id=f"api-key:{settings.tenant_id}", role="service")

    raise AuthenticationError("Invalid API key")


# ── Ownership helpers (D-3) ─────────────────────────────


def _is_admin(user: CurrentUser) -> bool:
    return user.is_admin and user.role in {"admin", "super_admin"} and bool(user.admin_id)


def _user_uuid(user: CurrentUser) -> UUID:
    """Coerce CurrentUser.user_id (string) → UUID for DB filtering.

    Anonymous users carry a UUID4 in ``sub`` (Plan 007 D-1 — the JWT role
    flag distinguishes them from registered users, not the id format).
    """
    return UUID(user.user_id)


async def ensure_session_owned(
    conversation_id: UUID,
    *,
    db: AsyncSession,
    user: CurrentUser,
) -> None:
    """Raise NotFoundError if the session is missing OR not owned by ``user``.

    A single 404 covers both cases so that the existence of cids belonging
    to other users is not leaked to attackers.
    """
    if _is_admin(user):
        exists = await db.scalar(
            select(func.count(ChatSession.id)).where(
                ChatSession.id == conversation_id,
                ChatSession.admin_id == user.admin_id,
                ChatSession.tenant_id == settings.tenant_id,
            ),
        )
        if not exists:
            raise NotFoundError("Conversation", str(conversation_id))
        return

    exists = await db.scalar(
        select(func.count(ChatSession.id)).where(
            ChatSession.id == conversation_id,
            ChatSession.user_id == _user_uuid(user),
            ChatSession.tenant_id == settings.tenant_id,
        ),
    )
    if not exists:
        # Log the ownership violation (vs plain non-existence) so a security
        # team can later distinguish probing from genuine 404s.
        logger.info(
            "ownership_check_failed",
            resource="conversation",
            resource_id=str(conversation_id),
            actor_user_id=user.user_id,
            actor_role=user.role,
        )
        raise NotFoundError("Conversation", str(conversation_id))


async def ensure_message_owned(
    message_id: UUID,
    *,
    db: AsyncSession,
    user: CurrentUser,
) -> None:
    """Same as ``ensure_session_owned`` but for chat_messages.id via JOIN.

    Used by ``POST /feedback`` to verify the user owns the parent session
    before recording feedback against the message.
    """
    if _is_admin(user):
        exists = await db.scalar(
            select(func.count(ChatMessage.id))
            .join(ChatSession, ChatMessage.session_id == ChatSession.id)
            .where(
                ChatMessage.id == message_id,
                ChatSession.admin_id == user.admin_id,
                ChatSession.tenant_id == settings.tenant_id,
            ),
        )
        if not exists:
            raise NotFoundError("Message", str(message_id))
        return

    exists = await db.scalar(
        select(func.count(ChatMessage.id))
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .where(
            ChatMessage.id == message_id,
            ChatSession.user_id == _user_uuid(user),
            ChatSession.tenant_id == settings.tenant_id,
        ),
    )
    if not exists:
        logger.info(
            "ownership_check_failed",
            resource="message",
            resource_id=str(message_id),
            actor_user_id=user.user_id,
            actor_role=user.role,
        )
        raise NotFoundError("Message", str(message_id))
