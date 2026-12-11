"""Celery application instance for ingest-worker."""

from celery import Celery
from celery.signals import worker_process_shutdown
from common.logging import setup_logging

from app.config import settings
from app.telemetry import telemetry

setup_logging(debug=settings.debug)

celery = Celery(
    "ingest-worker",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Seoul",
    enable_utc=True,
    task_default_queue=settings.ingest_queue_name,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=200,
    worker_hijack_root_logger=False,
    result_expires=7200,
    broker_connection_retry_on_startup=True,
    # False(디버깅용 임시 조치): True였을 때 task_acks_late와 맞물려, 워커가 SIGKILL(OOM
    # 등)로 죽으면 ack가 안 된 메시지를 Redis가 계속 재전달했다. 이건 task 데코레이터의
    # max_retries와 무관하게 동작해서, 특정 문서 하나가 30여 초 간격으로 무한히 재시도
    # 되며 워커를 반복해서 죽이는 현상으로 이어졌다. False로 두면 워커 손실 시 해당
    # 태스크는 그냥 실패 처리되고 재전달되지 않는다.
    task_reject_on_worker_lost=False,
    imports=("app.tasks.ingest", "app.tasks.nl2sql"),
    task_routes={
        "app.tasks.ingest.*": {"queue": settings.ingest_queue_name},
        "ingest.*": {"queue": settings.ingest_queue_name},
        "app.tasks.nl2sql.*": {"queue": settings.ingest_queue_name},
        "nl2sql.*": {"queue": settings.ingest_queue_name},
    },
)

# Explicit imports ensure tasks are registered with Celery on worker boot.
# autodiscover_tasks() does not load app.tasks.ingest/nl2sql in this package layout.
from app.tasks import ingest, nl2sql  # noqa: E402,F401


@worker_process_shutdown.connect
def _flush_langfuse_on_shutdown(**_: object) -> None:
    telemetry.flush()
