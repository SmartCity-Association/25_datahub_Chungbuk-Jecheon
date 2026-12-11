"""Celery client for dispatching admin ingest jobs to ingest-worker."""

from __future__ import annotations

from celery import Celery
from celery.result import AsyncResult

from app.config import settings

celery_client = Celery(
    "admin-api-ingest-client",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery_client.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
)


def dispatch_ingest(
    *,
    file_path: str,
    filename: str,
    content_type: str,
    organization_code: str | None = None,
    source_type: str | None = None,
    document_title: str | None = None,
    access_scope: str = "close",
    is_conversation: bool = False,
    conversation_id: str | None = None,
) -> AsyncResult:
    """Dispatch one uploaded document to the ingest-worker pipeline."""
    kwargs = {
        "file_path": file_path,
        "filename": filename,
        "content_type": content_type,
        "organization_code": organization_code,
        "access_scope": access_scope,
        "is_conversation": is_conversation,
        "conversation_id": conversation_id,
    }
    if source_type:
        kwargs["data_source_type"] = source_type
    if document_title:
        kwargs["document_title"] = document_title
    return celery_client.send_task("ingest.process_document", kwargs=kwargs, queue=settings.ingest_queue_name)


def dispatch_ingest_object(
    *,
    object_key: str,
    filename: str,
    content_type: str,
    checksum: str | None = None,
    parent_job_id: str | None = None,
    organization_code: str | None = None,
    data_source_id: str | None = None,
    data_source_type: str | None = None,
    document_title: str | None = None,
    access_scope: str = "close",
    is_conversation: bool = False,
    conversation_id: str | None = None,
) -> AsyncResult:
    """Dispatch one existing RustFS object to the ingest-worker pipeline."""
    kwargs = {
        "object_key": object_key,
        "filename": filename,
        "content_type": content_type,
        "access_scope": access_scope,
        "is_conversation": is_conversation,
        "conversation_id": conversation_id,
    }
    if checksum:
        kwargs["checksum"] = checksum
    if parent_job_id:
        kwargs["parent_job_id"] = parent_job_id
    if organization_code:
        kwargs["organization_code"] = organization_code
    if data_source_id:
        kwargs["data_source_id"] = data_source_id
    if data_source_type:
        kwargs["data_source_type"] = data_source_type
    if document_title:
        kwargs["document_title"] = document_title
    return celery_client.send_task("ingest.process_document", kwargs=kwargs, queue=settings.ingest_queue_name)


def dispatch_dataset_ingest(
    *,
    file_path: str,
    filename: str,
    document_title: str,
    access_scope: str = "close",
    organization_code: str | None = None,
) -> AsyncResult:
    """Dispatch one uploaded CSV/xlsx dataset to the ingest-worker NL2SQL pipeline.

    Always sends file_path (never object_key), same as dispatch_ingest for a
    fresh RAG upload — the ingest-worker task reads this shared-volume path
    and, since the pipeline was aligned with RAG's, uploads it to RustFS
    itself (getting source_path/checksum/object_key) before creating the
    physical table. filename is passed through as the retained original's
    display name.
    """
    kwargs = {
        "file_path": file_path,
        "filename": filename,
        "document_title": document_title,
        "access_scope": access_scope,
    }
    if organization_code:
        kwargs["organization_code"] = organization_code
    return celery_client.send_task("nl2sql.ingest_dataset", kwargs=kwargs, queue=settings.ingest_queue_name)


def dispatch_batch_ingest(*, file_entries: list[dict]) -> AsyncResult:
    """Dispatch a batch of document entries to ingest-worker."""
    return celery_client.send_task(
        "ingest.batch_process",
        kwargs={"file_entries": file_entries},
        queue=settings.ingest_queue_name,
    )


def dispatch_parse_preview(
    *,
    file_path: str,
    filename: str,
    content_type: str,
    organization_code: str | None = None,
) -> AsyncResult:
    """Dispatch a parser preview job without persistence/indexing side effects."""
    return celery_client.send_task(
        "ingest.preview_document",
        kwargs={
            "file_path": file_path,
            "filename": filename,
            "content_type": content_type,
            "organization_code": organization_code,
        },
        queue=settings.ingest_queue_name,
    )


def get_task_status(task_id: str) -> dict:
    """Return the public status for one Celery task."""
    result = AsyncResult(task_id, app=celery_client)
    response = {
        "task_id": task_id,
        "status": result.status.lower() if result.status else "unknown",
    }
    if result.ready():
        if result.successful():
            response["result"] = result.result
            response["status"] = "completed"
        else:
            response["status"] = "failed"
            response["error"] = str(result.result)
    return response


def get_job_status(job_id: str) -> dict:
    """Return single-task status or aggregate batch status when the result is a batch parent."""
    result = AsyncResult(job_id, app=celery_client)
    if result.ready() and result.successful() and _looks_like_batch_result(result.result):
        return get_batch_status(job_id)
    return get_task_status(job_id)


def get_batch_status(job_id: str) -> dict:
    """Aggregate a batch parent task and its child task statuses."""
    parent = AsyncResult(job_id, app=celery_client)
    if not parent.ready():
        parent_status = _public_status(parent.status)
        return _build_batch_response(
            job_id=job_id,
            documents=[],
            total_files=0,
            status="queued" if parent_status == "queued" else parent_status,
        )
    if not parent.successful():
        return _build_batch_response(
            job_id=job_id,
            documents=[],
            total_files=0,
            status="failed",
            error=str(parent.result),
        )

    payload = parent.result if isinstance(parent.result, dict) else {}
    document_refs = _document_refs_from_batch_payload(payload)
    documents = [_build_child_document_status(ref) for ref in document_refs]
    return _build_batch_response(
        job_id=job_id,
        documents=documents,
        total_files=int(payload.get("total") or len(documents)),
        subtask_ids=[doc["task_id"] for doc in documents if doc.get("task_id")],
    )


def get_task_progress(task_id: str) -> dict | None:
    """Read worker progress from Redis when available."""
    import redis as sync_redis

    r = sync_redis.Redis.from_url(settings.redis_url, decode_responses=True)
    key = f"task:progress:{task_id}"
    data = r.hgetall(key)
    r.close()
    return data or None


def _looks_like_batch_result(result: object) -> bool:
    return isinstance(result, dict) and ("documents" in result or "subtask_ids" in result) and "total" in result


def _document_refs_from_batch_payload(payload: dict) -> list[dict]:
    if isinstance(payload.get("documents"), list):
        return payload["documents"]
    refs = []
    for index, task_id in enumerate(payload.get("subtask_ids") or []):
        refs.append({"index": index, "task_id": task_id})
    return refs


def _build_child_document_status(ref: dict) -> dict:
    task_id = ref.get("task_id")
    child = AsyncResult(task_id, app=celery_client)
    progress = get_task_progress(task_id)
    status = _public_status(child.status)
    document = {
        "index": ref.get("index"),
        "task_id": task_id,
        "filename": ref.get("filename"),
        "content_type": ref.get("content_type"),
        "status": status,
    }
    _copy_present_fields(
        document,
        ref,
        ("object_key", "checksum", "source", "parent_job_id", "organization_code", "data_source_id"),
    )
    if progress:
        document["progress"] = progress
        if progress.get("status"):
            document["status"] = progress["status"]
    if child.ready():
        if isinstance(child.result, dict):
            _copy_present_fields(document, child.result, ("object_key", "checksum", "source", "data_source_id"))
        if child.successful():
            document["status"] = "completed"
            if isinstance(child.result, dict):
                for field in (
                    "document_id",
                    "total_chunks",
                    "upserted_points",
                    "processing_time_ms",
                    "stage_timings_ms",
                    "parser",
                    "parser_metadata",
                ):
                    if field in child.result:
                        document[field] = child.result[field]
        else:
            document["status"] = "failed"
            document["error"] = str(child.result)
    return document


def _copy_present_fields(target: dict, source: dict, fields: tuple[str, ...]) -> None:
    for field in fields:
        if field in source and source[field] is not None:
            target[field] = source[field]


def _build_batch_response(
    *,
    job_id: str,
    documents: list[dict],
    total_files: int,
    status: str | None = None,
    subtask_ids: list[str] | None = None,
    error: str | None = None,
) -> dict:
    queued_files = sum(1 for doc in documents if doc.get("status") == "queued")
    processing_files = sum(1 for doc in documents if doc.get("status") in {"processing", "retry", "started"})
    completed_files = sum(1 for doc in documents if doc.get("status") == "completed")
    failed_files = sum(1 for doc in documents if doc.get("status") == "failed")
    processed_files = completed_files + failed_files
    if status is None:
        if total_files == 0:
            status = "queued"
        elif queued_files or processing_files:
            status = "processing"
        elif failed_files:
            status = "failed"
        else:
            status = "completed"
    response = {
        "job_id": job_id,
        "status": status,
        "total_files": total_files,
        "queued_files": queued_files,
        "processing_files": processing_files,
        "completed_files": completed_files,
        "failed_files": failed_files,
        "processed_files": processed_files,
        "progress_percent": round((processed_files / total_files) * 100) if total_files else 0,
        "documents": documents,
    }
    if subtask_ids is not None:
        response["subtask_ids"] = subtask_ids
    if error:
        response["error"] = error
    return response


def _public_status(status: str | None) -> str:
    status = (status or "UNKNOWN").upper()
    if status == "SUCCESS":
        return "completed"
    if status in {"FAILURE", "REVOKED"}:
        return "failed"
    if status == "PENDING":
        return "queued"
    if status in {"STARTED", "RETRY"}:
        return "processing"
    return status.lower()
