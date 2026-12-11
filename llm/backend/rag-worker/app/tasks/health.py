"""Health-check tasks for rag-worker.

Used by chat-api's `/health/worker` endpoint to verify the end-to-end
Celery path (broker → worker → result backend) without depending on
external engines (LLM / Embedding / Search).
"""

from __future__ import annotations

import json
import socket
import time
from typing import Any

import redis as sync_redis
from common.logging import get_logger

from app.celery_app import celery
from app.config import settings

logger = get_logger(__name__)


@celery.task(name="rag.ping", bind=True, max_retries=0, acks_late=True)
def ping(self, *, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Lightweight ping task — no external dependencies.

    Returns:
        {
            "pong": True,
            "task_id": "...",
            "worker": "celery@<hostname>",
            "echo": <payload>,
            "ts": <epoch_seconds>,
        }
    """
    return {
        "pong": True,
        "task_id": self.request.id,
        "worker": self.request.hostname or socket.gethostname(),
        "echo": payload or {},
        "ts": time.time(),
    }


@celery.task(name="rag.ping_stream", bind=True, max_retries=0, acks_late=True)
def ping_stream(self, *, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ping task that also exercises the Redis Pub/Sub streaming path.

    Publishes three events to ``stream:{task_id}`` so the API layer can
    verify SSE relay end-to-end:

        1. ``{"type": "token",    "data": "pong"}``
        2. ``{"type": "metadata", "data": {"worker": ..., "echo": ...}}``
        3. ``{"type": "done",     "data": null}``
    """
    task_id = self.request.id
    channel = f"stream:{task_id}"
    worker = self.request.hostname or socket.gethostname()

    r = sync_redis.Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        for event in (
            {"type": "token", "data": "pong"},
            {"type": "metadata", "data": {"worker": worker, "echo": payload or {}}},
            {"type": "done", "data": None},
        ):
            r.publish(channel, json.dumps(event, ensure_ascii=False))
    finally:
        r.close()

    return {"pong": True, "task_id": task_id, "worker": worker, "channel": channel}
