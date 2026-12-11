from __future__ import annotations

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass
from urllib.parse import urlencode

import redis.asyncio as aioredis
from fastapi import HTTPException, Response, status

from app.config import settings
from app.security.admin_auth import AdminUser

STATE_PREFIX = "admin:oidc:state:"
SESSION_PREFIX = "admin:session:"
# 중앙 로그아웃 통지는 sid 또는 sub로 온다. 그 값으로 우리 세션을 찾기 위한 색인(Redis set).
SID_INDEX_PREFIX = "admin:sso:sid:"
SUB_INDEX_PREFIX = "admin:sso:sub:"
LOGOUT_JTI_PREFIX = "admin:sso:logout-jti:"
# 포털 로그아웃 후 callback으로 돌아올 때의 state. 포털은 등록된 callback만 복귀 주소로 받는다.
# 로그인 state는 임의 값이라 겹치지 않고, 이 값으로는 포털 로그인 화면으로 이동만 한다.
POST_LOGOUT_STATE = "post-logout"
# 만료된 state로 로그인을 다시 시작했다는 표시. state 저장소 자체가 어긋난 환경에서
# callback과 포털 사이를 무한히 오가지 않도록 다시 시작은 한 번만 허용한다.
LOGIN_RESTART_COOKIE = "admin_oidc_restart"
LOGIN_RESTART_COOKIE_MAX_AGE_SECONDS = 60

# auth_time(인증 시각)을 ID Token에 필수로 담아 달라고 요청한다.
_ID_TOKEN_CLAIMS = {
    "id_token": {
        "auth_time": {"essential": True},
    }
}


@dataclass(frozen=True)
class LoginRequest:
    state: str
    nonce: str
    code_challenge: str


def ensure_sso_configured() -> None:
    if not (settings.sso_issuer_url and settings.sso_client_id):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="SSO is not configured")


def _code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_authorization_url(login: LoginRequest) -> str:
    query = urlencode(
        {
            "client_id": settings.sso_client_id,
            "redirect_uri": settings.auth_oidc_redirect_uri,
            "response_type": "code",
            "scope": settings.sso_scope,
            "state": login.state,
            "nonce": login.nonce,
            "code_challenge": login.code_challenge,
            "code_challenge_method": "S256",
            "max_age": settings.sso_max_age_seconds,
            "claims": json.dumps(_ID_TOKEN_CLAIMS, separators=(",", ":")),
        }
    )
    return f"{settings.sso_authorization_url}?{query}"


def build_end_session_url(id_token_hint: str | None) -> str | None:
    """포털 세션까지 끝내는 주소. id_token_hint가 있어야 포털이 확인 화면 없이 로그아웃한다."""
    if not settings.sso_issuer_url or not settings.sso_client_id:
        return None
    params = {
        "client_id": settings.sso_client_id,
        "post_logout_redirect_uri": settings.auth_oidc_redirect_uri,
        "state": POST_LOGOUT_STATE,
    }
    if id_token_hint:
        params["id_token_hint"] = id_token_hint
    return f"{settings.sso_end_session_url}?{urlencode(params)}"


async def create_login_state(redis: aioredis.Redis) -> LoginRequest:
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    await redis.setex(
        f"{STATE_PREFIX}{state}",
        settings.sso_login_state_ttl_seconds,
        json.dumps({"nonce": nonce, "code_verifier": code_verifier}),
    )
    return LoginRequest(state=state, nonce=nonce, code_challenge=_code_challenge(code_verifier))


async def consume_login_state(redis: aioredis.Redis, state: str) -> dict:
    key = f"{STATE_PREFIX}{state}"
    value = await redis.get(key)
    if not value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OIDC state")
    await redis.delete(key)
    data = json.loads(value)
    return data if isinstance(data, dict) else {}


def _index_keys(sid: str | None, subject: str | None) -> list[str]:
    keys = []
    if sid:
        keys.append(f"{SID_INDEX_PREFIX}{sid}")
    if subject:
        keys.append(f"{SUB_INDEX_PREFIX}{subject}")
    return keys


async def create_session(
    redis: aioredis.Redis,
    user: AdminUser,
    sid: str | None = None,
    id_token_hint: str | None = None,
) -> str:
    session_id = secrets.token_urlsafe(32)
    payload = {**_user_to_session(user), "sid": sid, "id_token_hint": id_token_hint}
    await redis.setex(
        f"{SESSION_PREFIX}{session_id}",
        settings.auth_session_ttl_seconds,
        json.dumps(payload, ensure_ascii=False),
    )
    for index_key in _index_keys(sid, user.external_subject):
        await redis.sadd(index_key, session_id)
        await redis.expire(index_key, settings.auth_session_ttl_seconds)
    return session_id


async def get_session_logout_hint(redis: aioredis.Redis, session_id: str) -> str | None:
    payload = await redis.get(f"{SESSION_PREFIX}{session_id}")
    if not payload:
        return None
    return json.loads(payload).get("id_token_hint")


async def get_session_user(redis: aioredis.Redis, session_id: str) -> AdminUser | None:
    payload = await redis.get(f"{SESSION_PREFIX}{session_id}")
    if not payload:
        return None
    data = json.loads(payload)
    return AdminUser(
        user_id=str(data["user_id"]),
        username=data.get("username"),
        roles=tuple(data.get("roles") or ()),
        external_idp=data.get("external_idp"),
        external_subject=data.get("external_subject"),
        user_type=data.get("user_type"),
        organization_codes=tuple(data.get("organization_codes") or ()),
        is_superadmin=bool(data.get("is_superadmin")),
    )


async def delete_session(redis: aioredis.Redis, session_id: str) -> bool:
    """세션을 지우고 색인에서도 뺀다. 세션이 실제로 있었으면 True."""
    key = f"{SESSION_PREFIX}{session_id}"
    payload = await redis.get(key)
    await redis.delete(key)
    if not payload:
        return False
    try:
        data = json.loads(payload)
    except ValueError:
        return True
    if isinstance(data, dict):
        for index_key in _index_keys(data.get("sid"), data.get("external_subject")):
            await redis.srem(index_key, session_id)
    return True


async def _delete_indexed_sessions(redis: aioredis.Redis, index_key: str) -> int:
    deleted = 0
    for session_id in await redis.smembers(index_key):
        if await delete_session(redis, session_id):
            deleted += 1
    await redis.delete(index_key)
    return deleted


async def end_sso_sessions(redis: aioredis.Redis, *, sid: str, subject: str) -> int:
    """중앙 로그아웃 통지에 해당하는 우리 세션을 지우고 지운 개수를 돌려준다.

    sid가 있으면 그 로그인 세션만 끝낸다. sid로 찾은 세션이 없을 때만(토큰에 sid가
    없었던 로그인 등) sub로 그 사용자의 세션 전체를 끝낸다.
    """
    deleted = 0
    if sid:
        deleted = await _delete_indexed_sessions(redis, f"{SID_INDEX_PREFIX}{sid}")
    if deleted == 0 and subject:
        deleted = await _delete_indexed_sessions(redis, f"{SUB_INDEX_PREFIX}{subject}")
    return deleted


async def claim_logout_jti(redis: aioredis.Redis, jti: str) -> bool:
    """처음 보는 jti면 True. 재전송된 통지면 False."""
    return bool(await redis.set(f"{LOGOUT_JTI_PREFIX}{jti}", "1", nx=True, ex=settings.sso_logout_jti_ttl_seconds))


async def release_logout_jti(redis: aioredis.Redis, jti: str) -> None:
    await redis.delete(f"{LOGOUT_JTI_PREFIX}{jti}")


def set_session_cookie(response: Response, session_id: str) -> None:
    response.set_cookie(
        settings.auth_session_cookie_name,
        session_id,
        max_age=settings.auth_session_ttl_seconds,
        httponly=True,
        secure=settings.auth_session_cookie_secure,
        samesite=settings.auth_session_cookie_samesite,
        domain=settings.auth_session_cookie_domain or None,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.auth_session_cookie_name,
        domain=settings.auth_session_cookie_domain or None,
        path="/",
    )


def _user_to_session(user: AdminUser) -> dict:
    return {
        "user_id": user.user_id,
        "username": user.username,
        "roles": list(user.roles),
        "external_idp": user.external_idp,
        "external_subject": user.external_subject,
        "user_type": user.user_type,
        "organization_codes": list(user.organization_codes),
        "is_superadmin": user.is_superadmin,
    }
