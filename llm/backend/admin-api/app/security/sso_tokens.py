from __future__ import annotations

import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import HTTPException, status
from jose import JWTError, jwt

from app.config import settings
from app.security.admin_auth import AdminUser

logger = logging.getLogger(__name__)

_BACKCHANNEL_LOGOUT_EVENT = "http://schemas.openid.net/event/backchannel-logout"

_jwks_cache: dict[str, Any] | None = None
_jwks_cache_expires_at = 0.0
_jwks_last_fetch_at = 0.0


class SsoTokenError(Exception):
    """토큰·코드가 유효하지 않다. 호출자는 401로 응답한다."""


class SsoUnavailableError(Exception):
    """중앙 SSO에 연결할 수 없거나 5xx를 돌려줬다. 호출자는 502로 응답한다."""


@dataclass(frozen=True)
class SsoIdentity:
    issuer: str
    subject: str
    key: str
    username: str
    name: str
    email: str
    department: str
    sid: str


@dataclass(frozen=True)
class LogoutNotice:
    jti: str
    sid: str
    subject: str


def _require_issuer_and_client_id() -> None:
    if not (settings.sso_issuer_url and settings.sso_client_id):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="SSO is not configured")


def _require_client_settings() -> None:
    if not (settings.sso_issuer_url and settings.sso_client_id and settings.sso_client_secret):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="SSO is not configured")


def _require_audience_setting() -> None:
    if not settings.sso_audience:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="SSO is not configured")


async def exchange_code_for_token(code: str, code_verifier: str) -> dict:
    _require_client_settings()
    data = {
        "grant_type": "authorization_code",
        "client_id": settings.sso_client_id,
        "client_secret": settings.sso_client_secret,
        "code": code,
        "redirect_uri": settings.auth_oidc_redirect_uri,
        "code_verifier": code_verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=settings.sso_http_timeout_seconds) as client:
            response = await client.post(
                settings.sso_token_url,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    except httpx.HTTPError as exc:
        raise SsoUnavailableError("SSO token endpoint is unreachable") from exc

    if response.status_code >= 500:
        raise SsoUnavailableError("SSO token endpoint failed")
    if response.status_code >= 400:
        # 코드·secret·토큰은 남기지 않고 오류 코드(invalid_grant 등)만 남긴다.
        logger.warning("SSO token exchange rejected: %s", _error_code(response))
        raise SsoTokenError("code exchange failed")

    try:
        payload = response.json()
    except ValueError as exc:
        raise SsoTokenError("token response is not JSON") from exc
    if not isinstance(payload, dict) or not payload.get("access_token") or not payload.get("id_token"):
        raise SsoTokenError("token response is missing tokens")
    return payload


def _error_code(response: httpx.Response) -> str:
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return "unknown"
    return error[:64] if isinstance(error, str) else "unknown"


async def _fetch_jwks_document() -> dict:
    async with httpx.AsyncClient(timeout=settings.sso_http_timeout_seconds) as client:
        response = await client.get(settings.sso_jwks_url)
        response.raise_for_status()
        document = response.json()
    if not isinstance(document, dict):
        raise ValueError("JWKS is not an object")
    return document


async def _refresh_jwks() -> None:
    global _jwks_cache, _jwks_cache_expires_at, _jwks_last_fetch_at
    try:
        document = await _fetch_jwks_document()
    except (httpx.HTTPError, ValueError) as exc:
        raise SsoUnavailableError("SSO signing keys could not be fetched") from exc
    now = time.monotonic()
    _jwks_cache = document
    _jwks_cache_expires_at = now + settings.sso_jwks_cache_seconds
    _jwks_last_fetch_at = now


def _find_jwk(kid: str | None) -> dict | None:
    keys = (_jwks_cache or {}).get("keys") or []
    if kid:
        return next((key for key in keys if key.get("kid") == kid), None)
    return keys[0] if len(keys) == 1 else None


async def _get_jwk(kid: str | None) -> dict:
    if _jwks_cache is None or time.monotonic() >= _jwks_cache_expires_at:
        await _refresh_jwks()
    jwk = _find_jwk(kid)
    # 키가 교체됐을 수 있으니 한 번 다시 받아 본다. 잘못된 kid로 중앙 SSO를 계속
    # 두드리지 않도록 재조회 간격을 둔다.
    if jwk is None and time.monotonic() - _jwks_last_fetch_at >= settings.sso_jwks_min_refetch_seconds:
        await _refresh_jwks()
        jwk = _find_jwk(kid)
    if jwk is None:
        raise SsoTokenError("signing key not found")
    return jwk


async def _decode(token: str, *, audience: str, require_exp: bool = True) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except JWTError as exc:
        raise SsoTokenError("malformed token") from exc
    jwk = await _get_jwk(header.get("kid"))
    try:
        return jwt.decode(
            token,
            jwk,
            algorithms=[settings.sso_algorithm],
            audience=audience,
            issuer=settings.sso_issuer_url,
            options={
                "leeway": settings.sso_clock_skew_seconds,
                "verify_at_hash": False,
                # aud가 아예 없는 토큰은 python-jose가 audience 검사를 건너뛰므로 필수로 요구한다.
                "require_aud": True,
                "require_exp": require_exp,
                "require_iat": True,
            },
        )
    except JWTError as exc:
        raise SsoTokenError("token verification failed") from exc


def _require_not_issued_in_future(claims: dict) -> None:
    if float(claims["iat"]) > time.time() + settings.sso_clock_skew_seconds:
        raise SsoTokenError("token is issued in the future")


async def verify_id_token(token: str, *, nonce: str) -> dict:
    _require_client_settings()
    claims = await _decode(token, audience=settings.sso_client_id)

    token_nonce = claims.get("nonce")
    if not nonce or not isinstance(token_nonce, str) or not secrets.compare_digest(token_nonce, nonce):
        raise SsoTokenError("nonce mismatch")

    auth_time = claims.get("auth_time")
    if isinstance(auth_time, bool) or not isinstance(auth_time, int | float):
        raise SsoTokenError("auth_time is missing")
    now = time.time()
    if auth_time > now + settings.sso_clock_skew_seconds:
        raise SsoTokenError("auth_time is in the future")
    if now - auth_time > settings.sso_max_age_seconds + settings.sso_clock_skew_seconds:
        raise SsoTokenError("authentication is too old")

    _require_not_issued_in_future(claims)
    return claims


async def verify_access_token(token: str) -> dict:
    _require_audience_setting()
    claims = await _decode(token, audience=settings.sso_audience)

    # ID Token을 API Bearer로 쓰는 것을 막는다.
    if claims.get("typ") != "Bearer":
        raise SsoTokenError("not a bearer access token")
    _require_not_issued_in_future(claims)
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        raise SsoTokenError("sub is missing")
    return claims


async def verify_logout_token(token: str) -> LogoutNotice:
    """중앙 SSO가 보내는 backchannel logout 통지의 logout_token을 검증한다.

    로그아웃 토큰은 exp가 없을 수 있어(OIDC Back-Channel Logout) exp는 있을 때만 검증한다.
    """
    _require_issuer_and_client_id()
    claims = await _decode(token, audience=settings.sso_client_id, require_exp=False)

    events = claims.get("events")
    if not isinstance(events, dict) or _BACKCHANNEL_LOGOUT_EVENT not in events:
        raise SsoTokenError("not a backchannel logout token")
    # nonce가 있는 토큰은 ID Token이므로 로그아웃 통지로 받지 않는다.
    if "nonce" in claims:
        raise SsoTokenError("logout token must not contain nonce")
    jti = claims.get("jti")
    if not isinstance(jti, str) or not jti:
        raise SsoTokenError("jti is missing")
    if time.time() - float(claims["iat"]) > settings.sso_logout_token_max_age_seconds + settings.sso_clock_skew_seconds:
        raise SsoTokenError("logout token is too old")
    _require_not_issued_in_future(claims)
    sid = _text_claim(claims, "sid")
    subject = _text_claim(claims, "sub")
    if not sid and not subject:
        raise SsoTokenError("sid or sub is required")
    return LogoutNotice(jti=jti, sid=sid, subject=subject)


def _text_claim(claims: dict, name: str) -> str:
    value = claims.get(name)
    return value if isinstance(value, str) else ""


def build_identity(access_claims: dict, id_claims: dict) -> SsoIdentity:
    subject = access_claims["sub"]
    if id_claims.get("sub") != subject:
        raise SsoTokenError("ID token and access token belong to different users")
    username = _text_claim(access_claims, "preferred_username")
    if not username:
        raise SsoTokenError("preferred_username is missing")
    return SsoIdentity(
        issuer=settings.sso_issuer_url,
        subject=subject,
        key=_text_claim(access_claims, "key") or subject,
        username=username,
        name=_text_claim(access_claims, "name"),
        email=_text_claim(access_claims, "email"),
        department=_text_claim(access_claims, "department"),
        # 중앙 로그아웃 통지(backchannel logout)가 이 값으로 세션을 찾는다.
        sid=_text_claim(id_claims, "sid") or _text_claim(access_claims, "sid"),
    )


def _stable_user_id(identity: SsoIdentity) -> str:
    # chat-api가 관리자 대화의 user_id를 UUID로 읽는다. key는 UUID라고 명세에 있지만,
    # 아니면 (issuer, sub)에서 항상 같은 UUID를 만들어 같은 사람이 같은 id를 갖게 한다.
    try:
        return str(uuid.UUID(identity.key))
    except ValueError:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{identity.issuer}|{identity.subject}"))


def to_admin_user(identity: SsoIdentity) -> AdminUser:
    # 포털이 admin.access 관리자에게만 토큰을 발급하므로 로그인한 모두를 admin으로 본다.
    return AdminUser(
        user_id=_stable_user_id(identity),
        username=identity.username,
        roles=("admin",),
        external_idp=identity.issuer,
        external_subject=identity.subject,
        user_type="operator",
        organization_codes=settings.sso_organization_code_list,
        is_superadmin=False,
    )
