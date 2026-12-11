from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse

from app.config import settings

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def create_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        settings.auth_csrf_cookie_name,
        token,
        max_age=settings.auth_session_ttl_seconds,
        httponly=False,
        secure=settings.auth_session_cookie_secure,
        samesite=settings.auth_session_cookie_samesite,
        domain=settings.auth_session_cookie_domain or None,
        path="/",
    )


def clear_csrf_cookie(response: Response) -> None:
    response.delete_cookie(
        settings.auth_csrf_cookie_name,
        domain=settings.auth_session_cookie_domain or None,
        path="/",
    )


def add_csrf_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def csrf_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if _should_skip_csrf(request):
            return await call_next(request)

        cookie_token = request.cookies.get(settings.auth_csrf_cookie_name)
        header_token = request.headers.get(settings.auth_csrf_header_name)
        if (
            not cookie_token
            or not header_token
            or not secrets.compare_digest(cookie_token, header_token)
        ):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Invalid CSRF token"},
            )

        return await call_next(request)


def _should_skip_csrf(request: Request) -> bool:
    if not settings.auth_enabled or not settings.auth_bff_enabled or not settings.auth_csrf_enabled:
        return True
    if request.method.upper() in SAFE_METHODS:
        return True
    return not request.cookies.get(settings.auth_session_cookie_name)
