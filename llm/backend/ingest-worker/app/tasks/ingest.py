"""Celery task로 문서 처리 파이프라인을 실행하는 ingest-worker의 작업 정의"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import redis as sync_redis
from celery.utils.log import get_task_logger

from app.celery_app import celery
from app.config import settings
from app.indexing import metadata_db
from app.indexing.qdrant_writer import delete_document_points, upsert_to_qdrant
from app.models.retired_metadata import clean_parser_metadata
from app.parsers import validate_document_type
from app.pipeline import run_offline_pipeline
from app.storage.operations import delete_object, download_object
from app.tagging.access_control import normalize_access_scope, normalize_conversation_link
from app.telemetry import telemetry

logger = get_task_logger(__name__)
PROGRESS_TTL_SECONDS = 7 * 24 * 60 * 60


class EmptyChunkResultError(ValueError):
    """Parsing produced zero chunks — nothing to index, and retrying the same file won't help."""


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


def _rollback_qdrant_upsert(result, *, task_id: str) -> None:
    """Undo a successful Qdrant upsert after a downstream metadata_db failure.

    Without this, a Qdrant write that succeeds followed by a Postgres
    failure leaves vector points with no corresponding ``ingest.documents``
    row: orphaned data that never surfaces in the document list, download,
    or delete flows and is invisible to admin reconciliation (which starts
    from the Postgres row). Chunks can land in different target collections
    (see qdrant_writer.upsert_to_qdrant), so every collection actually used
    for this document must be swept.
    """
    document_id = result.metadata.document_id
    target_collections = sorted({chunk.target_collection or settings.qdrant_collection for chunk in result.chunks})
    for target_collection in target_collections:
        try:
            delete_document_points(document_id, collection_name=target_collection)
        except Exception:
            logger.error(
                "qdrant_rollback_failed",
                extra={"task_id": task_id, "document_id": document_id, "collection": target_collection},
                exc_info=True,
            )


def _rollback_rustfs_upload(object_key: str, *, task_id: str) -> None:
    """Undo a successful RustFS upload after a downstream Qdrant/Postgres failure.

    Only called for an object_key this task itself uploaded (never for
    existing_object_key reindex runs, which reference a prior upload that
    isn't this run's to delete) — otherwise a failure midway through
    Qdrant/Postgres writes would leave the original file stranded in RustFS
    with no ``ingest.documents`` row pointing at it.
    """
    try:
        delete_object(object_key=object_key)
    except Exception:
        logger.error(
            "rustfs_rollback_failed",
            extra={"task_id": task_id, "object_key": object_key},
            exc_info=True,
        )


@celery.task(name="ingest.process_document", bind=True, max_retries=0, acks_late=True)
def process_document(
    self,
    *,
    filename: str,
    content_type: str,
    file_path: str | None = None,
    object_key: str | None = None,
    checksum: str | None = None,
    parent_job_id: str | None = None,
    organization_code: str | None = None,
    data_source_id: str | None = None,
    data_source_type: str | None = None,
    # Compatibility for queued tasks from the old producer; never read or stored.
    department: str | None = None,
    document_title: str | None = None,
    access_scope: str | None = None,
    is_conversation: bool = False,
    conversation_id: str | None = None,
    parser_metadata: dict | None = None,
) -> dict:
    """단일 문서 처리 작업. Celery task로 실행되며, run_offline_pipeline()을 호출하여 전체 파이프라인을 수행합니다."""
    task_id = self.request.id
    start = time.perf_counter()
    logger.info("ingest_start", extra={"task_id": task_id, "document_filename": filename})
    _progress_update(task_id, status="processing", progress=0, message="Starting pipeline")
    source_path = Path(file_path) if file_path else None

    try:
        validate_document_type(filename)
        resolved_access_scope = normalize_access_scope(access_scope)
        resolved_is_conversation, resolved_conversation_id = normalize_conversation_link(
            is_conversation=is_conversation,
            conversation_id=conversation_id,
        )
        resolved_organization_code = _resolve_organization_code(organization_code)
        with telemetry.trace(
            name="ingest_worker.process_document",
            metadata={"task_id": task_id, "filename": filename, "content_type": content_type},
            input_payload={"file_path": file_path, "object_key": object_key},
        ):
            source_path = _resolve_process_source(
                file_path=file_path,
                object_key=object_key,
                filename=filename,
            )
            _progress_update(task_id, status="processing", progress=10, message="Parsing and chunking")
            result = run_offline_pipeline(
                source_path,
                original_filename=filename,
                upload_to_storage=object_key is None,
                existing_object_key=object_key,
                storage_tenant_id=settings.tenant_id,
                storage_organization_code=resolved_organization_code,
                storage_conversation_id=resolved_conversation_id if resolved_is_conversation else None,
            )
            _apply_ingest_metadata_overrides(
                result,
                organization_code=resolved_organization_code,
                data_source_id=data_source_id,
                data_source_type=data_source_type,
                document_title=document_title,
                access_scope=resolved_access_scope,
                is_conversation=resolved_is_conversation,
                conversation_id=resolved_conversation_id,
                parser_metadata=parser_metadata,
            )

            _progress_update(
                task_id, status="processing", progress=50, message=f"Embedding {len(result.chunks)} chunks"
            )
            # Non-None only when this run performed a fresh RustFS upload (the
            # object_key param was None) — a reindex passes an existing_object_key
            # from a prior run, which isn't this run's upload to roll back.
            freshly_uploaded_object_key = result.metadata.object_key if object_key is None else None
            try:
                if not result.chunks:
                    raise EmptyChunkResultError(
                        f"{filename}: parsing produced 0 chunks — nothing to index."
                    )
                upserted = upsert_to_qdrant(
                    result,
                    collection_name=settings.qdrant_collection,
                    sparse_model=settings.sparse_model,
                )

                _progress_update(task_id, status="processing", progress=90, message="Saving metadata")
                from app.indexing.metadata_db import save_pipeline_result

                metadata_started_at = time.perf_counter()
                save_pipeline_result(result)
                result.timings_ms["metadata_db_save_ms"] = int(
                    round((time.perf_counter() - metadata_started_at) * 1000)
                )
            except Exception:
                logger.error("ingest_pipeline_failed_after_upload", extra={"task_id": task_id}, exc_info=True)
                _rollback_qdrant_upsert(result, task_id=task_id)
                if freshly_uploaded_object_key:
                    _rollback_rustfs_upload(freshly_uploaded_object_key, task_id=task_id)
                raise

            elapsed_ms = int(round((time.perf_counter() - start) * 1000))
            _progress_update(task_id, status="completed", progress=100, message="Done")

            return {
                "document_id": result.metadata.document_id,
                "filename": filename,
                "total_chunks": len(result.chunks),
                "upserted_points": upserted,
                "processing_time_ms": elapsed_ms,
                "stage_timings_ms": result.timings_ms,
                "parser": result.metadata.parser,
                "parser_metadata": result.metadata.parser_metadata,
                "object_key": result.metadata.object_key,
                "checksum": checksum or result.metadata.checksum,
                "parent_job_id": parent_job_id,
                "tenant_id": result.metadata.tenant_id,
                "organization_code": result.metadata.organization_code,
                "data_source_id": result.metadata.data_source_id,
                "access_scope": result.metadata.access_scope,
                "is_conversation": result.metadata.is_conversation,
                "conversation_id": result.metadata.conversation_id,
                "status": "completed",
            }
    except Exception as exc:
        _progress_update(task_id, status="failed", progress=-1, message=str(exc)[:500])
        logger.error("ingest_failed", extra={"task_id": task_id, "error": str(exc)})
        # 재시도 비활성화(디버깅용 임시 조치): OOM(SIGKILL)으로 워커가 죽는 문서가
        # task_acks_late+task_reject_on_worker_lost(celery_app.py)로 인해 max_retries와
        # 무관하게 브로커에서 무한 재전달되며 30여 초 간격으로 계속 죽는 현상이 있었다.
        # 원인 조사 중 변수를 줄이기 위해 self.retry() 호출을 없애고 그대로 실패시킨다.
        raise
    finally:
        if source_path is not None and source_path.exists():
            source_path.unlink()


@celery.task(name="ingest.delete_user_document", bind=True, max_retries=1, acks_late=True)
def delete_user_document(
    self,
    *,
    document_id: str,
    conversation_id: str,
    user_id: str | None = None,
) -> dict:
    """Physically remove a user-uploaded conversation document."""
    task_id = self.request.id
    logger.info(
        "user_document_delete_start",
        extra={
            "task_id": task_id,
            "document_id": document_id,
            "conversation_id": conversation_id,
            "user_id": user_id,
        },
    )
    _progress_update(task_id, status="processing", progress=0, message="Starting user document cleanup")

    try:
        document = metadata_db.get_user_document_for_delete(
            document_id=document_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if document is None:
            raise ValueError("User document not found for the requested conversation")

        result = _delete_user_document_record(document=document, conversation_id=conversation_id)
        _progress_update(task_id, status="completed", progress=100, message="User document deleted")
        logger.info(
            "user_document_delete_done",
            extra={
                "task_id": task_id,
                "document_id": document_id,
                "conversation_id": conversation_id,
                "deleted_chunks": result["deleted_chunks"],
                "object_key": document.get("object_key"),
            },
        )
        return result
    except Exception as exc:
        _progress_update(task_id, status="failed", progress=-1, message=str(exc)[:500])
        logger.exception(
            "user_document_delete_failed",
            extra={
                "task_id": task_id,
                "document_id": document_id,
                "conversation_id": conversation_id,
            },
        )
        raise self.retry(exc=exc) from exc


@celery.task(name="ingest.delete_user_conversation_documents", bind=True, max_retries=1, acks_late=True)
def delete_user_conversation_documents(
    self,
    *,
    conversation_id: str,
    user_id: str,
) -> dict:
    """Physically remove all user-uploaded documents tied to one conversation."""
    task_id = self.request.id
    logger.info(
        "user_conversation_documents_delete_start",
        extra={"task_id": task_id, "conversation_id": conversation_id, "user_id": user_id},
    )
    _progress_update(task_id, status="processing", progress=0, message="Starting conversation document cleanup")

    try:
        documents = metadata_db.list_user_documents_for_delete(conversation_id=conversation_id, user_id=user_id)
        deleted_documents = []
        total = len(documents)
        for index, document in enumerate(documents, start=1):
            progress = 10 + int((index - 1) / max(total, 1) * 80)
            _progress_update(
                task_id,
                status="processing",
                progress=progress,
                message=f"Deleting conversation document {index}/{total}",
            )
            deleted_documents.append(_delete_user_document_record(document=document, conversation_id=conversation_id))

        result = {
            "conversation_id": conversation_id,
            "user_id": user_id,
            "status": "deleted",
            "total_documents": total,
            "deleted_documents": deleted_documents,
        }
        _progress_update(task_id, status="completed", progress=100, message="Conversation documents deleted")
        logger.info(
            "user_conversation_documents_delete_done",
            extra={"task_id": task_id, "conversation_id": conversation_id, "deleted_count": total},
        )
        return result
    except Exception as exc:
        _progress_update(task_id, status="failed", progress=-1, message=str(exc)[:500])
        logger.exception(
            "user_conversation_documents_delete_failed",
            extra={"task_id": task_id, "conversation_id": conversation_id},
        )
        raise self.retry(exc=exc) from exc


def _delete_user_document_record(*, document: dict, conversation_id: str) -> dict:
    document_id = str(document["document_id"])
    qdrant_result = delete_document_points(document_id)
    rustfs_result = _delete_user_document_object(document.get("object_key"))
    deleted_chunks = metadata_db.delete_chunks_and_mark_document_deleted(document_id)
    return {
        "document_id": document_id,
        "conversation_id": conversation_id,
        "status": "deleted",
        "document_title": document.get("document_title"),
        "deleted_chunks": deleted_chunks,
        "qdrant_delete": qdrant_result,
        "rustfs_delete": rustfs_result,
        "postgres_tombstone": "deleted",
    }


def _delete_user_document_object(object_key: str | None) -> dict:
    if not object_key:
        return {"sync_status": "skipped", "reason": "missing_object_key"}
    delete_object(object_key=object_key)
    return {"object_key": object_key, "sync_status": "completed", "deleted": True}


@celery.task(name="ingest.preview_document", bind=True, max_retries=0, acks_late=True)
def preview_document(
    self,
    *,
    file_path: str,
    filename: str,
    content_type: str,
    organization_code: str | None = None,
) -> dict:
    """파싱 결과 확인용 preview task. 외부 저장소/DB/vector store에는 쓰지 않습니다."""
    task_id = self.request.id
    start = time.perf_counter()
    logger.info("preview_start", extra={"task_id": task_id, "document_filename": filename})
    _progress_update(task_id, status="processing", progress=0, message="Starting parser preview")

    try:
        validate_document_type(filename)
        resolved_organization_code = _resolve_organization_code(organization_code)
        _progress_update(task_id, status="processing", progress=10, message="Parsing, cleaning, tagging, chunking")
        result = run_offline_pipeline(
            Path(file_path),
            original_filename=filename,
            upload_to_storage=False,
            storage_tenant_id=settings.tenant_id,
            storage_organization_code=resolved_organization_code,
        )
        _apply_ingest_metadata_overrides(result, organization_code=resolved_organization_code)
        elapsed_ms = int(round((time.perf_counter() - start) * 1000))
        payload = result.to_dict(include_nodes=True)
        payload.update(
            {
                "filename": filename,
                "content_type": content_type,
                "processing_time_ms": elapsed_ms,
                "parser": result.metadata.parser,
                "parser_metadata": result.metadata.parser_metadata,
                "status": "completed",
                "tenant_id": result.metadata.tenant_id,
                "organization_code": result.metadata.organization_code,
            }
        )
        _progress_update(task_id, status="completed", progress=100, message="Preview done")
        return payload
    except Exception as exc:
        _progress_update(task_id, status="failed", progress=-1, message=str(exc)[:500])
        logger.error("preview_failed", extra={"task_id": task_id, "error": str(exc)})
        raise
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


@celery.task(name="ingest.batch_process", bind=True, max_retries=0, acks_late=True)
def batch_process(self, *, file_entries: list[dict]) -> dict:
    """여러 문서를 일괄 처리하는 작업. 각 문서에 대해 process_document()를 서브태스크로 디스패치합니다."""
    task_id = self.request.id
    logger.info("batch_start job_id=%s total_files=%s", task_id, len(file_entries))
    _progress_update(task_id, status="processing", progress=0, message=f"Dispatching {len(file_entries)} documents")

    with telemetry.trace(
        name="ingest_worker.batch_process",
        metadata={"task_id": task_id, "count": len(file_entries)},
        input_payload={"file_count": len(file_entries)},
    ):
        subtask_ids = []
        documents = []
        for index, entry in enumerate(file_entries):
            result = process_document.apply_async(
                kwargs=_process_kwargs_from_entry(entry),
            )
            subtask_ids.append(result.id)
            documents.append(_document_ref_from_entry(index=index, task_id=result.id, entry=entry))
            logger.info(
                "batch_subtask_dispatched job_id=%s index=%s task_id=%s filename=%s",
                task_id,
                index,
                result.id,
                entry["filename"],
            )

    _progress_update(task_id, status="processing", progress=10, message=f"Dispatched {len(subtask_ids)} subtasks")
    logger.info(
        "batch_dispatched job_id=%s total_files=%s subtask_count=%s",
        task_id,
        len(file_entries),
        len(subtask_ids),
    )

    return {
        "job_id": task_id,
        "subtask_ids": subtask_ids,
        "documents": documents,
        "total": len(subtask_ids),
        "status": "dispatched",
    }


def _resolve_process_source(*, file_path: str | None, object_key: str | None, filename: str) -> Path:
    if file_path:
        return Path(file_path)
    if not object_key:
        raise ValueError("process_document requires either file_path or object_key")

    suffix = Path(filename).suffix.lower()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix="manifest_",
        suffix=suffix if suffix else ".bin",
        dir=settings.upload_dir,
        delete=False,
    ) as tmp:
        dest_path = Path(tmp.name)
    try:
        return download_object(object_key, dest_path=dest_path)
    except Exception:
        if dest_path.exists():
            dest_path.unlink()
        raise


def _process_kwargs_from_entry(entry: dict) -> dict:
    kwargs = {
        "filename": entry["filename"],
        "content_type": entry.get("content_type") or "application/octet-stream",
    }
    if entry.get("file_path"):
        kwargs["file_path"] = entry["file_path"]
    if entry.get("object_key"):
        kwargs["object_key"] = entry["object_key"]
    if entry.get("checksum"):
        kwargs["checksum"] = entry["checksum"]
    if entry.get("parent_job_id"):
        kwargs["parent_job_id"] = entry["parent_job_id"]
    if entry.get("organization_code"):
        kwargs["organization_code"] = entry["organization_code"]
    if entry.get("data_source_id"):
        kwargs["data_source_id"] = entry["data_source_id"]
    if entry.get("data_source_type"):
        kwargs["data_source_type"] = entry["data_source_type"]
    if entry.get("access_scope"):
        kwargs["access_scope"] = entry["access_scope"]
    if "is_conversation" in entry:
        kwargs["is_conversation"] = entry["is_conversation"]
    if entry.get("conversation_id"):
        kwargs["conversation_id"] = entry["conversation_id"]
    if entry.get("parser_metadata"):
        kwargs["parser_metadata"] = entry["parser_metadata"]
    if entry.get("document_title"):
        kwargs["document_title"] = entry["document_title"]
    return kwargs


def _document_ref_from_entry(*, index: int, task_id: str, entry: dict) -> dict:
    document = {
        "index": index,
        "task_id": task_id,
        "filename": entry["filename"],
        "content_type": entry.get("content_type") or "application/octet-stream",
        "status": "queued",
    }
    for field in (
        "object_key",
        "checksum",
        "source",
        "parent_job_id",
        "organization_code",
        "data_source_id",
        "data_source_type",
        "access_scope",
        "is_conversation",
        "conversation_id",
        "document_title",
    ):
        if field in entry and entry[field] is not None:
            document[field] = entry[field]
    return document


def _clean_ingest_metadata_value(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


def _resolve_organization_code(value: str | None) -> str | None:
    return _clean_ingest_metadata_value(value) or _clean_ingest_metadata_value(settings.organization_code)


def _apply_ingest_metadata_overrides(
    result,
    *,
    organization_code: str | None,
    data_source_id: str | None = None,
    data_source_type: str | None = None,
    document_title: str | None = None,
    access_scope: str | None = None,
    is_conversation: bool = False,
    conversation_id: str | None = None,
    parser_metadata: dict | None = None,
) -> None:
    resolved_organization_code = _resolve_organization_code(organization_code)
    resolved_data_source_type = _clean_ingest_metadata_value(data_source_type)
    resolved_document_title = _clean_ingest_metadata_value(document_title)
    resolved_access_scope = normalize_access_scope(access_scope)
    resolved_is_conversation, resolved_conversation_id = normalize_conversation_link(
        is_conversation=is_conversation,
        conversation_id=conversation_id,
    )
    result.metadata.tenant_id = settings.tenant_id
    result.metadata.organization_code = resolved_organization_code
    result.metadata.data_source_id = data_source_id
    if resolved_data_source_type:
        result.metadata.data_source_type = resolved_data_source_type
    if resolved_access_scope:
        result.metadata.access_scope = resolved_access_scope
    result.metadata.is_conversation = resolved_is_conversation
    result.metadata.conversation_id = resolved_conversation_id
    if resolved_document_title:
        result.metadata.document_title = resolved_document_title
    if parser_metadata:
        result.metadata.parser_metadata.update(clean_parser_metadata(parser_metadata))
    if resolved_conversation_id:
        result.metadata.parser_metadata["conversation_id"] = resolved_conversation_id
    else:
        result.metadata.parser_metadata.pop("conversation_id", None)
    result.metadata.parser_metadata["tenant_id"] = settings.tenant_id
    if resolved_organization_code:
        result.metadata.parser_metadata["organization_code"] = resolved_organization_code
    if data_source_id:
        result.metadata.parser_metadata["data_source_id"] = data_source_id
    if resolved_data_source_type:
        result.metadata.parser_metadata["ingest_data_source_type"] = resolved_data_source_type
    if resolved_access_scope:
        result.metadata.parser_metadata["ingest_access_scope"] = resolved_access_scope
    if resolved_document_title:
        result.metadata.parser_metadata["ingest_document_title"] = resolved_document_title
    for chunk in result.chunks:
        chunk.tenant_id = settings.tenant_id
        chunk.organization_code = resolved_organization_code
        chunk.data_source_id = data_source_id
        if resolved_data_source_type:
            chunk.data_source_type = resolved_data_source_type
        if resolved_access_scope:
            chunk.access_scope = resolved_access_scope
        chunk.is_conversation = resolved_is_conversation
        chunk.conversation_id = resolved_conversation_id
        if resolved_document_title:
            chunk.document_title = resolved_document_title
