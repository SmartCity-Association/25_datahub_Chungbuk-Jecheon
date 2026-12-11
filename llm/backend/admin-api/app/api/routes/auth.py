from __future__ import annotations

import logging
from typing import Annotated
from urllib.parse import parse_qs

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, RedirectResponse, Response

from app.config import settings
from app.database import get_redis
from app.schemas.auth import AdminChatTokenResponse, AdminMeResponse, LogoutResponse
from app.security.admin_auth import AdminUser, get_current_admin_user
from app.security.chat_tokens import (
    clear_refresh_cookie,
    create_chat_access_token,
    issue_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
    set_refresh_cookie,
    validate_chat_admin,
)
from app.security.csrf import clear_csrf_cookie, create_csrf_token, set_csrf_cookie
from app.security.session_auth import (
    LOGIN_RESTART_COOKIE,
    LOGIN_RESTART_COOKIE_MAX_AGE_SECONDS,
    POST_LOGOUT_STATE,
    build_authorization_url,
    build_end_session_url,
    claim_logout_jti,
    clear_session_cookie,
    consume_login_state,
    create_login_state,
    create_session,
    delete_session,
    end_sso_sessions,
    ensure_sso_configured,
    get_session_logout_hint,
    release_logout_jti,
    set_session_cookie,
)
from app.security.sso_tokens import (
    SsoTokenError,
    SsoUnavailableError,
    build_identity,
    exchange_code_for_token,
    to_admin_user,
    verify_access_token,
    verify_id_token,
    verify_logout_token,
)

logger = logging.getLogger(__name__)

# 로그아웃 통지(logout_token) 본문 상한. 서명된 JWT 하나라 이보다 클 일이 없다.
_MAX_LOGOUT_BODY_BYTES = 16 * 1024

router = APIRouter()


def _chat_token_payload(*, user_id: str, admin_id: str, role: str) -> dict:
    return AdminChatTokenResponse(
        access_token=create_chat_access_token(user_id=user_id, admin_id=admin_id, role=role),
        expires_in=settings.admin_chat_access_token_expire_minutes * 60,
        admin_id=admin_id,
    ).model_dump()


async def _restart_login(redis: aioredis.Redis) -> RedirectResponse:
    ensure_sso_configured()
    login_request = await create_login_state(redis)
    response = RedirectResponse(build_authorization_url(login_request), status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    response.set_cookie(
        LOGIN_RESTART_COOKIE,
        "1",
        max_age=LOGIN_RESTART_COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        secure=settings.auth_session_cookie_secure,
        samesite=settings.auth_session_cookie_samesite,
        path="/",
    )
    return response


@router.get("/login", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
async def login(redis: Annotated[aioredis.Redis, Depends(get_redis)]) -> RedirectResponse:
    if not settings.auth_enabled or not settings.auth_bff_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="BFF login is disabled")
    ensure_sso_configured()
    login_request = await create_login_state(redis)
    return RedirectResponse(build_authorization_url(login_request), status_code=status.HTTP_307_TEMPORARY_REDIRECT)


@router.get("/callback", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
async def callback(
    request: Request,
    state: Annotated[str, Query(min_length=1)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    code: Annotated[str | None, Query()] = None,
    error: Annotated[str | None, Query()] = None,
) -> RedirectResponse:
    if not settings.auth_enabled or not settings.auth_bff_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="BFF login is disabled")
    if state == POST_LOGOUT_STATE and not code and not error:
        # 포털 로그아웃의 복귀다. 세션을 만들지 않고 새 인가 요청으로 포털 로그인 화면에 보낸다.
        ensure_sso_configured()
        login_request = await create_login_state(redis)
        return RedirectResponse(build_authorization_url(login_request), status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    try:
        login_data = await consume_login_state(redis, state)
    except HTTPException:
        # 포털 로그인 화면에 10분 넘게 머물러 state가 만료된 경우 등이다. 함께 온 code는 버리고
        # 새 인가 요청을 보낸다. 포털에 방금 로그인했으면 다시 입력 없이 돌아온다.
        if request.cookies.get(LOGIN_RESTART_COOKIE):
            raise
        return await _restart_login(redis)
    if error:
        # 중앙 SSO가 거부했다(access_denied 등). state는 위에서 이미 소비했다.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO login was denied")
    if not code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing authorization code")
    nonce = login_data.get("nonce")
    code_verifier = login_data.get("code_verifier")
    if not nonce or not code_verifier:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OIDC state")
    try:
        token_payload = await exchange_code_for_token(code, code_verifier)
        id_claims = await verify_id_token(token_payload["id_token"], nonce=nonce)
        access_claims = await verify_access_token(token_payload["access_token"])
        identity = build_identity(access_claims, id_claims)
    except SsoTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="SSO authentication failed") from exc
    except SsoUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="SSO is unavailable") from exc
    user = to_admin_user(identity)
    # ID Token은 포털 로그아웃의 id_token_hint로만 세션에 함께 보관한다.
    session_id = await create_session(redis, user, sid=identity.sid, id_token_hint=token_payload["id_token"])
    response = RedirectResponse(settings.auth_frontend_redirect_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    set_session_cookie(response, session_id)
    set_csrf_cookie(response, create_csrf_token())
    response.delete_cookie(LOGIN_RESTART_COOKIE, path="/")
    return response


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: Request,
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> Response:
    """우리 세션을 끝내고 포털 세션까지 끝낼 주소를 돌려준다. 이동은 브라우저가 한다."""
    session_id = request.cookies.get(settings.auth_session_cookie_name)
    id_token_hint = None
    if session_id:
        id_token_hint = await get_session_logout_hint(redis, session_id)
        await delete_session(redis, session_id)
    raw_refresh_token = request.cookies.get(settings.admin_chat_refresh_cookie_name)
    if raw_refresh_token:
        await revoke_refresh_token(redis, raw_refresh_token)
    logout_url = build_end_session_url(id_token_hint) if settings.auth_enabled else None
    return _clear_logout_cookies({"logout_url": logout_url})


@router.post("/backchannel-logout")
async def backchannel_logout(
    request: Request,
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> Response:
    """중앙 SSO가 서버끼리 보내는 로그아웃 통지(OIDC Back-Channel Logout).

    사용자 브라우저가 아니라 포털 서버가 호출하므로 세션·CSRF 없이 logout_token의 서명으로만
    인증한다. 정상·중복 통지는 200, 잘못된 통지는 400.
    """
    if not settings.auth_enabled or not settings.auth_bff_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="BFF login is disabled")

    body = await request.body()
    if len(body) > _MAX_LOGOUT_BODY_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="logout_token is too large")
    logout_token = (parse_qs(body.decode("utf-8", errors="replace")).get("logout_token") or [""])[0]
    if not logout_token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="logout_token is required")

    try:
        notice = await verify_logout_token(logout_token)
    except SsoTokenError as exc:
        # 토큰 값은 남기지 않고 거부 사유만 남긴다.
        logger.warning("SSO backchannel logout rejected: %s", exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid logout token") from exc
    except SsoUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="SSO is unavailable") from exc

    headers = {"Cache-Control": "no-store"}
    if not await claim_logout_jti(redis, notice.jti):
        return Response(status_code=status.HTTP_200_OK, headers=headers)
    try:
        deleted = await end_sso_sessions(redis, sid=notice.sid, subject=notice.subject)
    except Exception:
        # 세션을 못 지웠는데 jti만 소비되면 포털의 재시도가 중복으로 처리되어 세션이 남는다.
        await release_logout_jti(redis, notice.jti)
        raise
    logger.info("SSO backchannel logout: ended %d session(s)", deleted)
    return Response(status_code=status.HTTP_200_OK, headers=headers)


def _clear_logout_cookies(response: Response | dict) -> Response:
    if isinstance(response, Response):
        clear_session_cookie(response)
        clear_csrf_cookie(response)
        clear_refresh_cookie(response)
        return response

    rendered = JSONResponse(response)
    clear_session_cookie(rendered)
    clear_csrf_cookie(rendered)
    clear_refresh_cookie(rendered)
    return rendered


@router.get("/me", response_model=AdminMeResponse)
async def get_me(
    current_user: Annotated[AdminUser, Depends(get_current_admin_user)],
) -> dict:
    return {
        "user_id": current_user.user_id,
        "username": current_user.username,
        "roles": list(current_user.roles),
        "role": current_user.role,
        "external_idp": current_user.external_idp,
        "external_subject": current_user.external_subject,
        "user_type": current_user.user_type,
        "organization_codes": list(current_user.organization_codes),
        "is_superadmin": current_user.is_superadmin,
    }


@router.post("/chat/admin", response_model=AdminChatTokenResponse)
async def issue_admin_chat_token(
    request: Request,
    current_user: Annotated[AdminUser, Depends(get_current_admin_user)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> Response:
    admin_id, role = validate_chat_admin(current_user)
    previous_refresh_token = request.cookies.get(settings.admin_chat_refresh_cookie_name)
    if previous_refresh_token:
        await revoke_refresh_token(redis, previous_refresh_token)
    refresh_token = await issue_refresh_token(
        redis,
        user_id=current_user.user_id,
        admin_id=admin_id,
        role=role,
    )
    response = JSONResponse(_chat_token_payload(user_id=current_user.user_id, admin_id=admin_id, role=role))
    set_refresh_cookie(response, refresh_token)
    return response


@router.post("/chat/refresh", response_model=AdminChatTokenResponse)
async def refresh_admin_chat_token(
    request: Request,
    current_user: Annotated[AdminUser, Depends(get_current_admin_user)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> Response:
    # Refresh Cookie는 99년짜리다. 세션을 요구하지 않으면 쿠키만 가진 쪽이 로그인 없이
    # 무기한 Access Token을 받아갈 수 있고, 로그아웃·세션 만료로도 끊기지 않는다.
    # 관리자 세션에 묶어 두면 세션이 사라지는 모든 경로가 곧 무효화 경로가 된다.
    raw_token = request.cookies.get(settings.admin_chat_refresh_cookie_name)
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh token")
    record, new_refresh_token = await rotate_refresh_token(redis, raw_token)
    # 세션 주인과 토큰 주인이 다르면 탈취한 쿠키를 자기 세션으로 갱신하는 셈이 된다.
    if record.user_id != current_user.user_id:
        await revoke_refresh_token(redis, new_refresh_token)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token does not belong to the session")
    response = JSONResponse(_chat_token_payload(user_id=record.user_id, admin_id=record.admin_id, role=record.role))
    set_refresh_cookie(response, new_refresh_token)
    return response


@router.post("/chat/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_admin_chat(
    request: Request,
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> Response:
    raw_token = request.cookies.get(settings.admin_chat_refresh_cookie_name)
    if raw_token:
        await revoke_refresh_token(redis, raw_token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_refresh_cookie(response)
    return response
