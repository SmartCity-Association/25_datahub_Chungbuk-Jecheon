"""Plan 017 — Celery task for per-conversation checkpoint cleanup.

Chat-api's ``DELETE /conversations/{cid}`` route dispatches
``rag.cleanup_session`` (fire-and-forget) after it has deleted the
conversation row. The task resolves the shared Redis-backed
:class:`~app.graphs.checkpointer.RedisCheckpointSaver` and invokes
``delete_thread(session_id)``, which does a SCAN + UNLINK over every
key under ``rag:ckpt:{session_id}:*``.

Design notes:

* The task is **idempotent** — ``delete_thread`` on an unknown thread
  is a no-op because the SCAN returns zero keys, so a Celery retry
  (broker redelivery, at-least-once) never double-fails.
* No Redis client is passed in; we call ``get_checkpointer()`` inside
  the task so tests that swap the singleton via
  :func:`app.graphs.checkpointer.set_checkpointer` see the override
  without patching this module.
* ``bind=True`` gives access to ``self.request.id`` for structured
  logging, matching the pattern used by :mod:`app.tasks.query`.
* We keep ``max_retries=1`` small because the cleanup is best-effort:
  a failure just means the keys get pruned by the 24h TTL instead.
* Chat-api dispatches with ``.apply_async()`` only (never ``.get()``) so
  this task's exceptions never propagate back to the HTTP response —
  but we still log them so ops has breadcrumbs if a conversation's
  checkpoint lingers past the expected window.
"""

from __future__ import annotations

from common.logging import get_logger

from app.celery_app import celery
from app.graphs.checkpointer import get_checkpointer

logger = get_logger(__name__)


@celery.task(
    name="rag.cleanup_session",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    acks_late=True,
)
def cleanup_session(self, *, session_id: str) -> dict:
    """Drop every checkpoint key associated with ``session_id``.

    Args:
        session_id: The conversation id (= LangGraph ``thread_id``)
            whose checkpoints should be removed. Chat-api passes
            ``str(conversation.id)`` verbatim.

    Returns:
        ``{"status": "ok", "session_id": <sid>}`` on success — the
        dict matches the other ``rag.*`` task shapes so ops can inspect
        task results uniformly in Flower.
    """
    task_id = self.request.id
    if not session_id:
        logger.warning("rag_cleanup_noop_empty_sid", task_id=task_id)
        return {"status": "noop", "session_id": session_id}

    logger.info(
        "rag_cleanup_start",
        task_id=task_id,
        session_id=session_id,
    )
    try:
        checkpointer = get_checkpointer()
        checkpointer.delete_thread(session_id)
    except Exception as exc:
        logger.error(
            "rag_cleanup_error",
            task_id=task_id,
            session_id=session_id,
            error=str(exc),
            error_type=type(exc).__name__,
            retries=self.request.retries,
            max_retries=self.max_retries,
        )
        # One retry — transient Redis blips (SCAN timeout, pool exhaust)
        # commonly self-resolve. If the retry also fails we surface the
        # original exception so Celery records the task as FAILED.
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
        raise

    logger.info(
        "rag_cleanup_done",
        task_id=task_id,
        session_id=session_id,
    )
    return {"status": "ok", "session_id": session_id}
