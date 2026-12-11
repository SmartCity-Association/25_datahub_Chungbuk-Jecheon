"""Authentication endpoints — anonymous JWT issuance + dev token.

Plan 007 D-1: anonymous users are first-class citizens. ``POST /auth/anonymous``
mints a fresh per-visitor JWT (24h TTL by default) so that every subsequent
call passes through the standard ``get_current_user`` → ownership pipeline
without special-casing for "no token".

Plan 007 D-2: ``POST /auth/token`` is a development convenience. In a real
deployment the gateway / a dedicated auth-service issues real-user tokens;
chat-api only needs to *verify* them with the shared ``JWT_SECRET_KEY``.
"""

from __future__ import annotations

import uuid
from typing import Literal

from common.auth import create_access_token
from common.logging import get_logger
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.config import settings
from app.metrics import record_user_access

router = APIRouter()
logger = get_logger(__name__)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user_id: str
    role: str
    expires_in: int  # seconds — convenient for clients that schedule renewal


class DevTokenRequest(BaseModel):
    """Body for the dev-only ``POST /auth/token`` endpoint."""

    user_id: str | None = None
    role: str = Field(default="user", max_length=32)


@router.post("/anonymous", response_model=TokenResponse)
async def issue_anonymous_token() -> TokenResponse:
    """Issue a fresh anonymous JWT.

    No body required — every call mints a brand-new identity. The client is
    expected to persist the returned ``access_token`` (e.g. localStorage)
    and present it as ``Authorization: Bearer <token>`` on all subsequent
    requests.

    The structured ``anonymous_token_issued`` log line lets analytics count
    distinct anonymous visitors after the fact (Plan 007 R2 — per-IP rate
    limiting is the real abuse defence and lands in Plan 008).
    """
    anon_id = str(uuid.uuid4())
    expire_minutes = settings.anon_jwt_expire_hours * 60
    token = create_access_token(
        user_id=anon_id,
        role="anonymous",
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=expire_minutes,
        principal_type="anonymous",
        tenant_id=settings.tenant_id,
    )

    logger.info(
        "anonymous_token_issued",
        user_id=anon_id,
        role="anonymous",
        expires_in_seconds=expire_minutes * 60,
    )
    record_user_access(role="anonymous")

    return TokenResponse(
        access_token=f"anonymous-{token}",
        user_id=anon_id,
        role="anonymous",
        expires_in=expire_minutes * 60,
    )


@router.post("/token", response_model=TokenResponse, include_in_schema=False)
async def issue_dev_token(body: DevTokenRequest) -> TokenResponse:
    """Dev-only: mint a token for an arbitrary ``user_id`` / ``role``.

    This endpoint is deliberately unavailable unless the application runs
    with ``DEBUG=true``.  Production callers receive a 404 so the route cannot
    be used as an arbitrary identity/role token mint.
    """
    if not settings.debug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    user_id = body.user_id or str(uuid.uuid4())
    expire_minutes = settings.jwt_access_token_expire_minutes
    token = create_access_token(
        user_id=user_id,
        role=body.role,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=expire_minutes,
    )
    return TokenResponse(
        access_token=token,
        user_id=user_id,
        role=body.role,
        expires_in=expire_minutes * 60,
    )
