"""ASGI middleware for HTTP request metrics (Prometheus)."""

from __future__ import annotations

import re
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings
from app.metrics import http_request_duration_seconds, http_requests_total

# RFC 4122-style UUID (low-cardinality metrics must not use raw id segments).
_UUID_SEGMENT_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
)


def _sanitize_path_segment(segment: str) -> str:
    if _UUID_SEGMENT_RE.match(segment):
        return "{id}"
    if segment.isdigit():
        return "{id}"
    return segment


def _sanitize_raw_path(path: str) -> str:
    """Collapse UUID-like and numeric path segments when no route template exists."""
    if not path:
        return "/"
    path = path.split("?", 1)[0]
    parts = path.split("/")
    sanitized = [_sanitize_path_segment(p) for p in parts]
    out = "/".join(sanitized)
    return out if out.startswith("/") else f"/{out}"


def _route_template(scope: Scope) -> str:
    method = scope.get("method", "") or ""
    route = scope.get("route")
    if route is not None:
        path = getattr(route, "path", None)
        if path:
            return f"{method} {path}"
    raw = scope.get("path") or ""
    return f"{method} {_sanitize_raw_path(str(raw))}"


def _is_metrics_path(scope: Scope) -> bool:
    path = scope.get("path") or ""
    if path == "/metrics":
        return True
    rp = (settings.root_path or "").strip().rstrip("/")
    return bool(rp) and path == f"{rp}/metrics"


class PrometheusMetricsMiddleware:
    """Record request count, status, and latency (histogram)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if _is_metrics_path(scope):
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "") or ""
        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # After routing, ``scope["route"]`` holds the matched template (when any).
            route = _route_template(scope)
            elapsed = time.perf_counter() - start
            status_str = str(status_code)
            http_requests_total.labels(
                method=method, route=route, status=status_str,
            ).inc()
            http_request_duration_seconds.labels(
                method=method, route=route,
            ).observe(elapsed)
