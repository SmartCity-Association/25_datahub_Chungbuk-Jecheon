from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.database import get_redis
from app.security.rbac import authorize_legacy_admin_roles

_DEV_SUPER_ADMIN = None


@dataclass(frozen=True)
class AdminUser:
    user_id: str
    username: str | None
    roles: tuple[str, ...]
    external_idp: str | None = None
    external_subject: str | None = None
    user_type: str | None = None
    organization_codes: tuple[str, ...] = ()
    is_superadmin: bool = False

    @property
    def role(self) -> str:
        if "super_admin" in self.roles:
            return "super_admin"
        if "owner" in self.roles:
            return "owner"
        if "admin" in self.roles:
            return "admin"
        if "member" in self.roles:
            return "member"
        if "viewer" in self.roles:
            return "viewer"
        return self.roles[0] if self.roles else "unknown"


async def get_current_admin_user(
    request: Request,
    redis: Annotated[aioredis.Redis | None, Depends(get_redis)] = None,
) -> AdminUser:
    if not settings.auth_enabled:
        return _dev_super_admin()

    # 관리자 인증은 중앙 SSO 로그인으로 만든 세션 쿠키 하나뿐이다.
    # Authorization 헤더는 인증 수단이 아니며 보지 않는다.
    session_user = await _get_current_session_user(request, redis)
    if session_user is not None:
        return session_user
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing or expired session")


def require_admin_roles(*allowed_roles: str):
    async def _require(user: Annotated[AdminUser, Depends(get_current_admin_user)]) -> AdminUser:
        if not authorize_legacy_admin_roles(user, allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role: {', '.join(allowed_roles)}",
            )
        return user

    return _require


async def _get_current_session_user(
    request: Request | None,
    redis: aioredis.Redis | None,
) -> AdminUser | None:
    if not settings.auth_bff_enabled or redis is None or request is None:
        return None
    session_id = request.cookies.get(settings.auth_session_cookie_name)
    if not session_id:
        return None

    from app.security.session_auth import get_session_user

    # 세션은 중앙 SSO 로그인 때 검증된 값으로 만들어진다. 계정 관리는 포털이 하므로
    # 우리 DB에서 사용자를 다시 조회하거나 상태를 검사하지 않는다.
    return await get_session_user(redis, session_id)


def _dev_super_admin() -> AdminUser:
    global _DEV_SUPER_ADMIN
    if _DEV_SUPER_ADMIN is None:
        _DEV_SUPER_ADMIN = AdminUser(
            user_id="00000000-0000-0000-0000-000000000001",
            username="dev-super-admin",
            roles=("super_admin",),
            external_idp="dev",
            external_subject="00000000-0000-0000-0000-000000000001",
            user_type="owner",
            organization_codes=("common",),
            is_superadmin=True,
        )
    return _DEV_SUPER_ADMIN
