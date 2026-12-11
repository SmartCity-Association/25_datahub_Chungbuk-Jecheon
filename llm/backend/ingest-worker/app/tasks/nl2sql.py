"""Celery task로 NL2SQL 데이터셋(CSV/xlsx) 수집 파이프라인을 실행하는 ingest-worker의 작업 정의"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

import redis as sync_redis
from celery.utils.log import get_task_logger

from app.celery_app import celery
from app.config import settings
from app.nl2sql.pipeline import CsvDatasetValidationError, ingest_dataset_file
from app.nl2sql.xlsx_converter import XlsxConversionError

logger = get_task_logger(__name__)
PROGRESS_TTL_SECONDS = 7 * 24 * 60 * 60
# The insert phase can call on_progress once per COPY batch (every 1000 rows) — on a
# million-row file that's 1000+ calls. Throttle those to at most one Redis write per
# second; validation/checkpoint updates (<95%, one-off) always go through immediately.
_PROGRESS_MIN_INTERVAL_SECONDS = 1.0


def _progress_update(task_id: str, *, status: str, progress: int, message: str) -> None:
    """주어진 task_id에 대한 진행률 정보를 Redis에 업데이트 (ingest-worker가 호출)"""
    try:
        r = sync_redis.Redis.from_url(settings.redis_url, decode_responses=True)
        key = f"task:progress:{task_id}"
        r.hset(key, mapping={"status": status, "progress": str(progress), "message": message})
        r.expire(key, PROGRESS_TTL_SECONDS)
        r.close()
    except Exception:
        logger.warning("progress_update_failed", extra={"task_id": task_id})


def _throttled_progress_reporter(task_id: str) -> Callable[[int, str], None]:
    """Wrap _progress_update with a minimum-interval throttle for the insert phase's frequent calls."""
    state = {"last_sent": 0.0}

    def _report(percent: int, message: str) -> None:
        now = time.monotonic()
        if percent < 95 and now - state["last_sent"] < _PROGRESS_MIN_INTERVAL_SECONDS:
            return
        state["last_sent"] = now
        _progress_update(task_id, status="processing", progress=percent, message=message)

    return _report


@celery.task(name="nl2sql.ingest_dataset", bind=True, max_retries=1, acks_late=True)
def ingest_dataset(
    self,
    *,
    filename: str,
    file_path: str,
    document_title: str,
    access_scope: str | None = None,
    description: str | None = None,
    organization_code: str | None = None,
) -> dict:
    """CSV/xlsx 데이터셋 하나를 처리하는 task.

    ``file_path``는 admin-api가 이미 저장해 둔, ingest-worker와 공유하는
    볼륨(``ingest-uploads``, 두 컨테이너 모두 ``/tmp/uploads``로 마운트) 상의
    경로다. download_object() 없이 이 경로를 그대로 읽어 검증/테이블 적재에
    쓰고, 처리가 끝나면(성공/실패 무관) 삭제한다 — 이건 이 task 실행 중에만
    필요한 임시 로컬 사본일 뿐이고, 원본 자체는 ``ingest_dataset_file``이
    RAG 문서와 동일하게 RustFS에 별도로 업로드해 영구 보관한다.
    """
    task_id = self.request.id
    start = time.perf_counter()
    logger.info("nl2sql_ingest_start", extra={"task_id": task_id, "document_filename": filename})
    _progress_update(task_id, status="processing", progress=0, message="Starting dataset ingest")

    source_path = Path(file_path)
    try:
        result = ingest_dataset_file(
            source_path,
            document_title=document_title,
            access_scope=access_scope,
            description=description,
            organization_code=organization_code,
            on_progress=_throttled_progress_reporter(task_id),
            original_filename=filename,
        )
        elapsed_ms = int(round((time.perf_counter() - start) * 1000))
        _progress_update(task_id, status="completed", progress=100, message="Done")
        return {
            "document_id": result.document_id,
            "table_name": result.table_name,
            "row_count": result.row_count,
            "filename": filename,
            "processing_time_ms": elapsed_ms,
            "status": "completed",
        }
    except (CsvDatasetValidationError, XlsxConversionError) as exc:
        # Never retryable: the file itself is the problem, not a transient failure.
        _progress_update(task_id, status="failed", progress=-1, message=str(exc)[:500])
        logger.error("nl2sql_ingest_validation_failed", extra={"task_id": task_id, "error": str(exc)})
        raise
    except Exception as exc:
        _progress_update(task_id, status="failed", progress=-1, message=str(exc)[:500])
        logger.error("nl2sql_ingest_failed", extra={"task_id": task_id, "error": str(exc)})
        raise self.retry(exc=exc) from exc
    finally:
        if source_path.exists():
            source_path.unlink()
