"""Celery application factory for all worker services.

Usage:
    from common.celery_app import create_celery_app
    celery = create_celery_app(
        service_name="rag-worker",
        broker_url="redis://:pass@redis:6379/1",
        result_backend="redis://:pass@redis:6379/2",
        task_modules=["app.tasks.query", "app.tasks.search"],
    )
"""

from __future__ import annotations

from celery import Celery


def create_celery_app(
    *,
    service_name: str,
    broker_url: str,
    result_backend: str,
    task_modules: list[str] | None = None,
    task_default_queue: str = "default",
) -> Celery:
    app = Celery(service_name, broker=broker_url, backend=result_backend)

    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="Asia/Seoul",
        enable_utc=True,
        task_default_queue=task_default_queue,
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        worker_max_tasks_per_child=500,
        result_expires=3600,
        broker_connection_retry_on_startup=True,
        task_reject_on_worker_lost=True,
    )

    if task_modules:
        app.autodiscover_tasks(task_modules, related_name=None, force=True)

    return app
