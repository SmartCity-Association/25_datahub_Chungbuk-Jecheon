"""Redis Pub/Sub streaming helper for worker → API real-time communication.

Workers publish token-by-token to a channel; the API subscribes and
forwards events as SSE to the client.

Channel naming convention: ``stream:{task_id}``
"""

from __future__ import annotations

import json
from typing import Any

import redis as sync_redis


class StreamPublisher:
    """Synchronous publisher used inside Celery worker tasks."""

    def __init__(self, redis_url: str, task_id: str) -> None:
        self._redis = sync_redis.Redis.from_url(redis_url, decode_responses=True)
        self._channel = f"stream:{task_id}"

    def publish(self, event_type: str, data: Any = None) -> None:
        payload = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
        self._redis.publish(self._channel, payload)

    def token(self, text: str) -> None:
        self.publish("token", text)

    def sources(self, sources: list[dict]) -> None:
        self.publish("sources", sources)

    def follow_up(self, questions: list[str]) -> None:
        self.publish("follow_up", questions)

    def metadata(self, meta: dict) -> None:
        self.publish("metadata", meta)

    def error(self, message: str) -> None:
        self.publish("error", message)

    def done(self) -> None:
        self.publish("done")

    def close(self) -> None:
        self._redis.close()

    def __enter__(self) -> StreamPublisher:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
