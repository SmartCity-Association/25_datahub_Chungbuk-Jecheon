"""Celery application instance for rag-worker."""

from celery import Celery
from celery.signals import worker_process_init, worker_process_shutdown
from common.logging import get_logger, setup_logging

from app.config import settings
from app.telemetry import telemetry

# Plan 012 C: structured JSON logging shared with chat-api.
# Configured once at worker boot so every task module that calls
# `common.logging.get_logger(__name__)` emits consistent logs.
setup_logging(debug=settings.debug)
logger = get_logger(__name__)

celery = Celery(
    "rag-worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Seoul",
    enable_utc=True,
    task_default_queue=settings.rag_queue_name,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=500,
    worker_hijack_root_logger=False,
    result_expires=3600,
    broker_connection_retry_on_startup=True,
    task_reject_on_worker_lost=True,
    task_routes={
        "app.tasks.query.*": {"queue": settings.rag_queue_name},
        "app.tasks.health.*": {"queue": settings.rag_queue_name},
        "app.tasks.cleanup.*": {"queue": settings.rag_queue_name},
    },
)

# Explicit imports ensure tasks are registered with Celery on worker boot.
# autodiscover_tasks() expects a Django-style layout (tasks.py per app),
# which doesn't fit our package layout, so we import directly.
#
# Plan 013: ``app.tasks.search`` was removed together with the search-engine
# container. The retrieval path now lives inside ``app.tasks.query`` via
# ``app.retrieval.QdrantRetriever``.
#
# Plan 017: ``app.tasks.cleanup`` registers ``rag.cleanup_session`` so
# chat-api's DELETE /conversations hook can fire-and-forget into the
# rag-worker queue to prune multi-turn Redis checkpoint keys.
from app.tasks import cleanup, health, query  # noqa: E402,F401


@worker_process_init.connect
def _prefetch_langfuse_prompts(**_: object) -> None:
    """Warm Langfuse SDK prompt cache once per worker process."""
    if not settings.langfuse_prompt_prefetch_enabled:
        return

    try:
        from app.prompts.provider import LangfusePromptProvider
        from app.tasks.query import get_prompt_provider

        provider = get_prompt_provider()
        if isinstance(provider, LangfusePromptProvider):
            provider.prefetch(settings.tenant_id, label=settings.langfuse_prompt_label)
    except Exception as exc:
        logger.warning(
            "langfuse_prompt_prefetch_failed",
            tenant_id=settings.tenant_id,
            error=str(exc),
            error_type=type(exc).__name__,
        )


@worker_process_shutdown.connect
def _flush_langfuse_on_shutdown(**_: object) -> None:
    telemetry.flush()
