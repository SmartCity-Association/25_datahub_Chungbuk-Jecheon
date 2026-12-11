from __future__ import annotations

import hashlib
import json
import re
import secrets
import uuid
from dataclasses import dataclass

import redis.asyncio as aioredis
from common.auth import create_access_token
from fastapi import HTTPException, Response, status

from app.config import settings
from app.security.admin_auth import AdminUser

REFRESH_PREFIX = "admin:chat:refresh:"
REVOKED_FAMILY_PREFIX = "admin:chat:refresh-family-revoked:"
ADMIN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")
ALLOWED_CHAT_ROLES = frozenset({"admin", "super_admin"})
_ADMIN_ID_INVALID_CHARS = re.compile(r"[^A-Za-z0-9_]")


@dataclass(frozen=True)
class RefreshRecord:
    user_id: str
    admin_id: str
    role: str
    family_id: str
    status: str = "active"


def chat_admin_id(username: str) -> str:
    """SSO 아이디(partner-test, test@example.invalid 등)를 채팅 토큰의 admin_id 규칙에 맞춘다.

    채팅 토큰은 ``{admin_id}-{jwt}`` 형태이고 첫 번째 하이픈에서 나누므로(common.auth)
    admin_id에는 영문·숫자·밑줄만 쓸 수 있다. 규칙에 맞지 않는 문자를 ``_``로 바꾸면
    ``a-b``와 ``a_b``가 같은 값이 되어 대화 기록을 공유하게 되므로, 바꾼 경우에만
    원래 아이디의 해시를 붙여 서로 다른 사람이 같은 값을 갖지 않게 한다.
    같은 아이디는 항상 같은 값이다.
    """
    username = username.strip()
    if not _ADMIN_ID_INVALID_CHARS.search(username):
        return username
    digest = hashlib.sha256(username.encode("utf-8")).hexdigest()[:8]
    return f"{_ADMIN_ID_INVALID_CHARS.sub('_', username)}_{digest}"


def validate_chat_admin(user: AdminUser) -> tuple[str, str]:
    admin_id = chat_admin_id(user.username or "")
    role = user.role
    if not ADMIN_ID_PATTERN.fullmatch(admin_id) or admin_id == "anonymous":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Valid admin_id is required")
    if role not in ALLOWED_CHAT_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin chat role is required")

    super_admin_id = settings.admin_chat_super_admin_id
    if role == "super_admin" and admin_id != super_admin_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="super_admin is restricted")
    if admin_id == super_admin_id and role != "super_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="cb_admin requires super_admin role")
    return admin_id, role


def create_chat_access_token(*, user_id: str, admin_id: str, role: str) -> str:
    inner_token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.admin_chat_access_token_expire_minutes,
        admin_id=admin_id,
        is_admin=True,
        principal_type="admin",
        tenant_id=settings.tenant_id,
    )
    return f"{admin_id}-{inner_token}"


def refresh_ttl_seconds() -> int:
    return settings.admin_chat_refresh_token_years * 365 * 24 * 60 * 60


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _refresh_key(token: str) -> str:
    return f"{REFRESH_PREFIX}{_token_hash(token)}"


def _family_key(family_id: str) -> str:
    return f"{REVOKED_FAMILY_PREFIX}{family_id}"


async def issue_refresh_token(
    redis: aioredis.Redis,
    *,
    user_id: str,
    admin_id: str,
    role: str,
    family_id: str | None = None,
) -> str:
    raw_token = secrets.token_urlsafe(64)
    record = RefreshRecord(
        user_id=user_id,
        admin_id=admin_id,
        role=role,
        family_id=family_id or str(uuid.uuid4()),
    )
    await redis.setex(
        _refresh_key(raw_token),
        refresh_ttl_seconds(),
        json.dumps(record.__dict__, ensure_ascii=True),
    )
    return raw_token


async def rotate_refresh_token(redis: aioredis.Redis, raw_token: str) -> tuple[RefreshRecord, str]:
    key = _refresh_key(raw_token)
    payload = await redis.get(key)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    record = RefreshRecord(**json.loads(payload))
    if await redis.get(_family_key(record.family_id)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token family revoked")
    if record.status != "active":
        await revoke_refresh_family(redis, record.family_id)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected")

    revoked = RefreshRecord(**{**record.__dict__, "status": "rotated"})
    await redis.setex(key, refresh_ttl_seconds(), json.dumps(revoked.__dict__, ensure_ascii=True))
    new_token = await issue_refresh_token(
        redis,
        user_id=record.user_id,
        admin_id=record.admin_id,
        role=record.role,
        family_id=record.family_id,
    )
    return record, new_token


async def revoke_refresh_token(redis: aioredis.Redis, raw_token: str) -> None:
    payload = await redis.get(_refresh_key(raw_token))
    if not payload:
        return
    record = RefreshRecord(**json.loads(payload))
    await revoke_refresh_family(redis, record.family_id)


async def revoke_refresh_family(redis: aioredis.Redis, family_id: str) -> None:
    await redis.setex(_family_key(family_id), refresh_ttl_seconds(), "1")


def set_refresh_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        settings.admin_chat_refresh_cookie_name,
        raw_token,
        max_age=refresh_ttl_seconds(),
        httponly=True,
        secure=settings.auth_session_cookie_secure,
        samesite="strict",
        domain=settings.auth_session_cookie_domain or None,
        path="/api/chat/auth",
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.admin_chat_refresh_cookie_name,
        domain=settings.auth_session_cookie_domain or None,
        path="/api/chat/auth",
    )
