"""포털 SSO access token으로 관리자 여부를 확인한다.

관리자는 챗봇 요청에 ``X-SSO-Access-Token`` 헤더를 더해 보낸다. 이 헤더가 있으면
포털 검증 API(``portal_admin_verify_url``)로 토큰을 확인한다.

  * 포털이 200이고 ``active``가 true이며 ``permissions``에 관리자 권한이 있음 → 관리자.
    결과를 짧게 캐시한다.
  * 포털이 401/403이거나 200이어도 관리자 권한이 없음 → ``AuthenticationError`` (401).
  * 포털에 닿지 않거나 5xx/429 → 판단할 수 없다. 일반 사용자로 내리지 않고 503을 낸다.

헤더가 없으면 일반 사용자이고 포털을 부르지 않는다. 토큰 원문은 로그와 캐시 키에 쓰지 않는다.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any

import httpx
from common.errors import AppError, AuthenticationError
from common.logging import get_logger
from fastapi import Header, status

from app.config import settings
from app.services.redis_provider import get_redis_client

logger = get_logger(__name__)

_CACHE_PREFIX = "chat:portal-admin:"
_VALID = "1"
_REJECTED = "0"


class PortalUnavailableError(AppError):
    """포털이 응답하지 않아 관리자 여부를 판단할 수 없다. (503)"""

    def __init__(self) -> None:
        super().__init__(
            "SSO verification is temporarily unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Retry the request shortly.",
        )


def _cache_key(token: str) -> str:
    return _CACHE_PREFIX + hashlib.sha256(token.encode()).hexdigest()


async def _cache_get(key: str) -> str | None:
    try:
        value = await get_redis_client().get(key)
    except Exception:  # noqa: BLE001 - 캐시 장애가 인증 경로를 막으면 안 된다.
        logger.warning("portal_admin_cache_read_failed")
        return None
    if isinstance(value, bytes):
        value = value.decode()
    return value


async def _cache_set(key: str, value: str, ttl_sec: int) -> None:
    if ttl_sec <= 0:
        return
    try:
        await get_redis_client().set(key, value, ex=ttl_sec)
    except Exception:  # noqa: BLE001
        logger.warning("portal_admin_cache_write_failed")


async def _call_portal(token: str) -> tuple[int, Any]:
    timeout = httpx.Timeout(
        settings.portal_admin_verify_timeout_sec,
        connect=settings.portal_admin_verify_connect_timeout_sec,
    )
    started = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                settings.portal_admin_verify_url,
                headers={"Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError as exc:
        logger.warning(
            "portal_admin_verify_unreachable",
            error_type=type(exc).__name__,
            elapsed_ms=int((time.monotonic() - started) * 1000),
        )
        raise PortalUnavailableError from exc
    logger.info(
        "portal_admin_verify_called",
        status_code=response.status_code,
        elapsed_ms=int((time.monotonic() - started) * 1000),
    )
    body: Any = None
    if response.status_code == status.HTTP_200_OK:
        try:
            body = response.json()
        except ValueError:
            body = None
    return response.status_code, body


def _is_admin_body(body: Any) -> bool:
    if not isinstance(body, dict) or body.get("active") is not True:
        return False
    permissions = body.get("permissions")
    return isinstance(permissions, list) and settings.portal_admin_required_permission in permissions


def _cache_ttl(body: dict[str, Any]) -> int:
    """포털이 알려 준 토큰 만료(exp)를 넘기지 않는 범위에서 캐시한다."""
    ttl = settings.portal_admin_cache_ttl_sec
    exp = body.get("exp")
    if isinstance(exp, (int, float)) and not isinstance(exp, bool):
        ttl = min(ttl, int(exp - time.time()))
    return ttl


async def is_portal_admin(token: str | None) -> bool:
    """토큰이 포털이 인정한 관리자 토큰이면 True. 헤더가 없으면 False."""
    if not token:
        return False
    if not settings.portal_admin_verify_url:
        logger.warning("portal_admin_verify_not_configured")
        return False

    key = _cache_key(token)
    cached = await _cache_get(key)
    if cached == _VALID:
        return True
    if cached == _REJECTED:
        raise AuthenticationError("Invalid SSO access token")

    status_code, body = await _call_portal(token)
    if status_code == status.HTTP_200_OK:
        if not isinstance(body, dict):
            # 계약과 다른 응답이다. 관리자 여부를 판단할 수 없으니 권한을 주지 않고 503을 낸다.
            logger.warning("portal_admin_verify_malformed_body")
            raise PortalUnavailableError
        if _is_admin_body(body):
            await _cache_set(key, _VALID, _cache_ttl(body))
            return True
        # 토큰은 유효하지만 관리자 권한이 없다.
        await _cache_set(key, _REJECTED, settings.portal_admin_reject_cache_ttl_sec)
        raise AuthenticationError("SSO access token has no admin permission")
    if status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
        await _cache_set(key, _REJECTED, settings.portal_admin_reject_cache_ttl_sec)
        raise AuthenticationError("Invalid SSO access token")
    logger.warning("portal_admin_verify_unexpected_status", status_code=status_code)
    raise PortalUnavailableError


async def get_portal_admin(
    x_sso_access_token: str | None = Header(default=None, alias="X-SSO-Access-Token"),
) -> bool:
    """FastAPI dependency. 관리자 요청이면 True, 헤더가 없으면 False."""
    return await is_portal_admin(x_sso_access_token)
