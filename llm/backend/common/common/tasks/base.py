"""Base Celery task classes with standardised retry and error handling."""

from __future__ import annotations

import json
from typing import Any

from celery import Task
from celery.utils.log import get_task_logger

logger = get_task_logger(__name__)

RETRY_POLICY = {
    "max_retries": 3,
    "default_retry_delay": 10,
    "retry_backoff": True,
    "retry_backoff_max": 120,
    "retry_jitter": True,
}


class BaseTask(Task):
    """Task with automatic structured logging and default retry policy."""

    autoretry_for = (Exception,)
    max_retries = RETRY_POLICY["max_retries"]
    default_retry_delay = RETRY_POLICY["default_retry_delay"]
    retry_backoff = RETRY_POLICY["retry_backoff"]
    retry_backoff_max = RETRY_POLICY["retry_backoff_max"]
    retry_jitter = RETRY_POLICY["retry_jitter"]

    def on_failure(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        logger.error("task_failed", extra={"task_id": task_id, "task_name": self.name, "error": str(exc)})

    def on_retry(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        logger.warning(
            "task_retry",
            extra={"task_id": task_id, "task_name": self.name, "attempt": self.request.retries + 1, "error": str(exc)},
        )

    def on_success(self, retval: Any, task_id: str, args: tuple, kwargs: dict) -> None:
        logger.info("task_success", extra={"task_id": task_id, "task_name": self.name})


class TrackedTask(BaseTask):
    """Task that publishes progress updates to Redis for status polling.

    Workers update a Redis hash ``task:progress:{task_id}`` with fields:
        status  — pending | processing | completed | failed
        progress — 0-100 integer
        message — human-readable stage description
    """

    def before_start(self, task_id: str, args: tuple, kwargs: dict) -> None:
        self._set_progress(task_id, status="processing", progress=0, message="Starting")

    def on_success(self, retval: Any, task_id: str, args: tuple, kwargs: dict) -> None:
        self._set_progress(task_id, status="completed", progress=100, message="Done")
        super().on_success(retval, task_id, args, kwargs)

    def on_failure(self, exc: Exception, task_id: str, args: tuple, kwargs: dict, einfo: Any) -> None:
        self._set_progress(task_id, status="failed", progress=-1, message=str(exc)[:500])
        super().on_failure(exc, task_id, args, kwargs, einfo)

    def update_progress(self, progress: int, message: str = "") -> None:
        self._set_progress(self.request.id, status="processing", progress=progress, message=message)

    def _set_progress(self, task_id: str, *, status: str, progress: int, message: str) -> None:
        try:
            import redis as sync_redis

            broker_url = self.app.conf.broker_url
            r = sync_redis.Redis.from_url(broker_url, decode_responses=True)
            key = f"task:progress:{task_id}"
            r.hset(key, mapping={"status": status, "progress": str(progress), "message": message})
            r.expire(key, 3600)
            r.close()
        except Exception:
            logger.warning("progress_update_failed", extra={"task_id": task_id})
