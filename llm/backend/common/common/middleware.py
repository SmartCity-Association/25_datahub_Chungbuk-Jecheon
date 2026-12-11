"""Reusable FastAPI middleware (pure ASGI implementation).

Implemented as raw ASGI middleware (not Starlette's BaseHTTPMiddleware) so
that exceptions raised inside route handlers propagate cleanly to
``ServerErrorMiddleware`` and the registered ``Exception`` handler. The
``BaseHTTPMiddleware`` wrapper begins streaming the response before the
inner app completes, which causes the framework's exception handler to be
unable to send a replacement response when a route raises.

See: https://www.starlette.io/middleware/#limitations  (BaseHTTPMiddleware)

Usage:
    from common.middleware import add_common_middleware
    add_common_middleware(app)
"""

from __future__ import annotations

import time
import uuid
from typing import Awaitable, Callable

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = structlog.get_logger(__name__)


class RequestIdMiddleware:
    """Attach a unique request ID to every request and bind it to structlog context.

    Reads ``X-Request-ID`` from the incoming request (generating a UUID if
    absent) and ensures the same value is set on the outgoing response
    header. Also binds the value into the structlog contextvars so logs
    emitted during the request are correlated.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _header_value(scope, b"x-request-id") or str(uuid.uuid4())

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            structlog.contextvars.clear_contextvars()


class AccessLogMiddleware:
    """Log method, path, status, and latency for every non-health request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        method: str = scope.get("method", "")
        start = time.perf_counter()
        status_code: int = 500  # default if no response.start seen (exception)

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if not path.startswith("/health"):
                elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
                logger.info(
                    "http_request",
                    method=method,
                    path=path,
                    status=status_code,
                    latency_ms=elapsed_ms,
                )


def _header_value(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers") or []:
        if key.lower() == name:
            try:
                return value.decode("latin-1")
            except UnicodeDecodeError:
                return None
    return None


def add_common_middleware(
    app: FastAPI,
    *,
    allowed_origins: list[str] | None = None,
) -> None:
    """Register the standard middleware stack in correct order.

    Order matters. ``app.add_middleware`` prepends, so the call sequence
    below results in the request flowing OUTERMOST → INNERMOST as:

        RequestIdMiddleware  →  AccessLogMiddleware  →  CORSMiddleware  →  app
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)


# Backwards-compatible re-export of the callable signature alias for type
# hints if any downstream code referenced it before.
RequestResponseEndpoint = Callable[..., Awaitable[None]]
