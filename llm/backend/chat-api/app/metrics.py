"""Prometheus metrics for chat-api (infra / service reliability)."""

from __future__ import annotations

import asyncio
import os
import time
from typing import TYPE_CHECKING

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    GCCollector,
    Histogram,
    PlatformCollector,
    ProcessCollector,
    generate_latest,
    multiprocess,
)

if TYPE_CHECKING:
    from app.services.stream_relay import StreamRelay

_HTTP_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    30.0,
    60.0,
    120.0,
    300.0,
)

_SSE_BUCKETS = (
    0.1,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    30.0,
    60.0,
    120.0,
    300.0,
    600.0,
)

_TTFT_BUCKETS = (
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    20.0,
    40.0,
    80.0,
    160.0,
)

http_requests_total = Counter(
    "chat_api_http_requests_total",
    "Total HTTP responses",
    labelnames=("method", "route", "status"),
)

user_access_total = Counter(
    "chat_api_user_access_total",
    "Total issued user access identities by low-cardinality role",
    labelnames=("role",),
)

anonymous_chat_used_total = Counter(
    "chat_api_anonymous_chat_used_total",
    "Total chat/RAG usage events from anonymous users",
)

http_request_duration_seconds = Histogram(
    "chat_api_http_request_duration_seconds",
    "HTTP request latency in seconds",
    labelnames=("method", "route"),
    buckets=_HTTP_BUCKETS,
)

sse_active_connections = Gauge(
    "chat_api_sse_active_connections",
    "In-flight SSE streams",
    labelnames=("route",),
    multiprocess_mode="livesum",
)

sse_stream_duration_seconds = Histogram(
    "chat_api_sse_stream_duration_seconds",
    "SSE stream wall time until handler exit",
    labelnames=("route",),
    buckets=_SSE_BUCKETS,
)

sse_ttft_seconds = Histogram(
    "chat_api_sse_ttft_seconds",
    "Time from SSE handler start until first token frame is sent",
    labelnames=("route",),
    buckets=_TTFT_BUCKETS,
)

sse_stream_ends_total = Counter(
    "chat_api_sse_stream_ends_total",
    "SSE streams by terminal reason",
    labelnames=("route", "reason"),
)


SSE_ROUTE_MESSAGES_STREAM = "POST /messages/{conversation_id}"
SSE_ROUTE_MESSAGES_RESUME = "GET /messages/{conversation_id}/stream/{stream_id}"
SSE_ROUTE_RAG_STREAM = "POST /rag/query"
SSE_ROUTE_RAG_STREAM_ALT = "POST /rag/query/stream"


def _role_label(role: str | None) -> str:
    if role in {"anonymous", "user", "admin"}:
        return role
    return "other"


def record_user_access(*, role: str | None) -> None:
    """Record a newly issued user identity without high-cardinality labels."""
    user_access_total.labels(role=_role_label(role)).inc()


def record_anonymous_chat_used() -> None:
    """Record one anonymous chat/RAG usage event."""
    anonymous_chat_used_total.inc()


def render_metrics() -> tuple[bytes, str]:
    """Render Prometheus metrics, aggregating gunicorn worker files when enabled."""
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        ProcessCollector(registry=registry)
        PlatformCollector(registry=registry)
        GCCollector(registry=registry)
        return generate_latest(registry), CONTENT_TYPE_LATEST
    return generate_latest(), CONTENT_TYPE_LATEST


def _map_relay_outcome(outcome: str) -> str:
    if outcome in ("timeout", "error", "redis_error", "completed"):
        return outcome
    # "running" or unknown — treat as completed after normal generator exit
    return "completed"


class SseStreamTracker:
    """Record SSE lifecycle metrics; call :meth:`finish` from ``finally``."""

    __slots__ = ("_route", "_start", "_ttft_observed")

    def __init__(self, route: str) -> None:
        self._route = route
        self._start = time.perf_counter()
        self._ttft_observed = False
        sse_active_connections.labels(route=route).inc()

    def observe_entry(self, entry_type: str) -> None:
        """Record TTFT once, only when the first LLM token is sent."""
        if self._ttft_observed or entry_type != "token":
            return
        self._ttft_observed = True
        sse_ttft_seconds.labels(route=self._route).observe(
            time.perf_counter() - self._start,
        )

    def finish(
        self,
        *,
        exc: BaseException | None,
        relay: StreamRelay | None,
    ) -> None:
        elapsed = time.perf_counter() - self._start
        sse_active_connections.labels(route=self._route).dec()
        sse_stream_duration_seconds.labels(route=self._route).observe(elapsed)

        if exc is not None:
            if isinstance(exc, asyncio.CancelledError):
                reason = "client_disconnect"
            else:
                reason = "handler_error"
        elif relay is not None:
            reason = _map_relay_outcome(relay.stream_outcome)
        else:
            reason = "completed"

        sse_stream_ends_total.labels(route=self._route, reason=reason).inc()
