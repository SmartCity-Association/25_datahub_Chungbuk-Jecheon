"""JWT authentication utilities.

Usage:
    from common.auth import create_access_token, get_current_user, AuthDep
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, ValidationError

_security = HTTPBearer(auto_error=False)


class TokenPayload(BaseModel):
    sub: str
    role: str = "user"
    admin_id: str | None = None
    is_admin: bool = False
    principal_type: str | None = None
    tenant_id: str | None = None
    jti: str | None = None
    iat: datetime | None = None
    exp: datetime | None = None


class CurrentUser(BaseModel):
    user_id: str
    role: str
    admin_id: str | None = None
    is_admin: bool = False
    principal_type: str | None = None
    tenant_id: str | None = None


_ADMIN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


def split_token_envelope(token: str) -> tuple[str | None, str]:
    """Split ``anonymous-{jwt}`` or ``{admin_id}-{jwt}`` at the first dash.

    Raw JWTs remain accepted so server-to-server callers and the frontend's
    already-split Authorization header use the same verifier.
    """

    prefix, separator, inner_token = token.partition("-")
    if not separator or inner_token.count(".") != 2:
        return None, token
    if prefix == "anonymous" or _ADMIN_ID_PATTERN.fullmatch(prefix):
        return prefix, inner_token
    return None, token


def create_access_token(
    *,
    user_id: str,
    role: str = "user",
    secret_key: str,
    algorithm: str = "HS256",
    expire_minutes: int = 30,
    admin_id: str | None = None,
    is_admin: bool = False,
    principal_type: str | None = None,
    tenant_id: str | None = None,
) -> str:
    issued_at = datetime.now(UTC)
    expire = issued_at + timedelta(minutes=expire_minutes)
    payload = {
        "sub": user_id,
        "role": role,
        "iat": issued_at,
        "exp": expire,
        "jti": str(uuid.uuid4()),
    }
    if admin_id is not None:
        payload["admin_id"] = admin_id
    if is_admin:
        payload["is_admin"] = True
    if principal_type is not None:
        payload["principal_type"] = principal_type
    if tenant_id is not None:
        payload["tenant_id"] = tenant_id
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_token(
    token: str,
    *,
    secret_key: str,
    algorithm: str = "HS256",
) -> TokenPayload:
    envelope_prefix, inner_token = split_token_envelope(token)
    try:
        data = jwt.decode(inner_token, secret_key, algorithms=[algorithm])
        payload = TokenPayload(**data)
        if envelope_prefix == "anonymous" and payload.principal_type != "anonymous":
            raise JWTError("anonymous token envelope does not match claims")
        if envelope_prefix not in (None, "anonymous"):
            if envelope_prefix != payload.admin_id:
                raise JWTError("admin token envelope does not match admin_id")
            if payload.principal_type != "admin" or not payload.is_admin:
                raise JWTError("admin token envelope does not match claims")
        return payload
    except (JWTError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc


def require_auth(
    secret_key: str,
    algorithm: str = "HS256",
):
    """FastAPI dependency factory that validates Bearer tokens."""

    async def _get_current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(_security),
    ) -> CurrentUser:
        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authorization header",
            )
        payload = decode_token(
            credentials.credentials,
            secret_key=secret_key,
            algorithm=algorithm,
        )
        return CurrentUser(
            user_id=payload.sub,
            role=payload.role,
            admin_id=payload.admin_id,
            is_admin=payload.is_admin,
            principal_type=payload.principal_type,
            tenant_id=payload.tenant_id,
        )

    return _get_current_user


def require_role(*allowed_roles: str):
    """Dependency that checks the current user has one of the allowed roles."""

    async def _check_role(user: CurrentUser) -> CurrentUser:
        if user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' not authorized",
            )
        return user

    return _check_role


AuthDep = Annotated[CurrentUser, Depends(_security)]
