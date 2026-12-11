"""System routes — worker connectivity / smoke checks.

These endpoints exercise the chat-api ↔ rag-worker Celery path and
(optionally) the Redis Pub/Sub streaming path, without touching any
external engines (LLM / Embedding / Search).

See: docs/plan/001-chat-api-worker-ping.md
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from celery.exceptions import TimeoutError as CeleryTimeoutError
from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse, StreamingResponse

from app.worker_client import (
    dispatch_ping,
    dispatch_ping_stream,
    subscribe_stream,
)

router = APIRouter()

DEFAULT_PING_TIMEOUT = 5.0


@router.get("/worker", tags=["system"])
async def worker_ping(
    msg: str | None = Query(default=None, max_length=200),
    timeout: float = Query(default=DEFAULT_PING_TIMEOUT, ge=0.5, le=30.0),
) -> JSONResponse:
    """Synchronous ping → returns worker hostname + RTT.

    Round-trip path:
        chat-api → Celery(broker db/1) → rag-worker → result(db/2) → chat-api
    """
    payload: dict[str, Any] = {"msg": msg} if msg is not None else {}

    start = time.perf_counter()
    async_result = dispatch_ping(payload=payload)

    try:
        result = await asyncio.to_thread(async_result.get, timeout=timeout, propagate=True)
    except CeleryTimeoutError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unreachable",
                "detail": f"Worker did not respond within {timeout}s",
                "task_id": async_result.id,
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={
                "status": "error",
                "detail": str(exc),
                "task_id": async_result.id,
            },
        )

    rtt_ms = round((time.perf_counter() - start) * 1000, 2)

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "status": "ok",
            "task_id": async_result.id,
            "worker": result.get("worker"),
            "rtt_ms": rtt_ms,
            "echo": result.get("echo", {}),
            "worker_ts": result.get("ts"),
        },
    )


@router.get("/worker/stream", tags=["system"])
async def worker_ping_stream(
    msg: str | None = Query(default=None, max_length=200),
):
    """Streaming ping → exercises Redis Pub/Sub relay.

    Emits SSE events: token → metadata → done
    """
    payload: dict[str, Any] = {"msg": msg} if msg is not None else {}
    async_result = dispatch_ping_stream(payload=payload)

    async def generate():
        yield f"data: {json.dumps({'type': 'task', 'data': {'task_id': async_result.id}}, ensure_ascii=False)}\n\n"
        async for event in subscribe_stream(async_result.id):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
