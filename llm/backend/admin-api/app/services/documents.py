from __future__ import annotations

import logging
import mimetypes
from collections.abc import Awaitable, Callable
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.document_types import DATAMART, NL2SQL, RESERVED_DATA_SOURCE_TYPES, is_vectorless
from app.ingest_worker_client import (
    dispatch_batch_ingest,
    dispatch_dataset_ingest,
    dispatch_ingest,
    dispatch_ingest_object,
    dispatch_parse_preview,
    get_batch_status,
    get_job_status,
    get_task_progress,
    get_task_status,
)
from app.repositories.documents import DocumentFilters, DocumentRepository
from app.repositories.nl2sql_datasets import NL2SQLDatasetRepository
from app.security.admin_auth import AdminUser
from app.security.chat_tokens import chat_admin_id
from app.services.datamart import (
    DatamartError,
    DatamartNotConfiguredError,
    DatamartTable,
    DatamartUnavailableError,
    format_column_list,
    inspect_table_async,
)
from app.services.object_storage import delete_object, generate_presigned_download_url
from app.services.qdrant_documents import QdrantDocumentClient, qdrant_document_client
from app.services.uploads import has_dataset_extension, is_pdf_object_reference, require_pdf_upload, save_upload_file

DOCUMENT_ACCESS_SCOPES = {"open", "close"}
logger = logging.getLogger(__name__)


def _reject_reserved_data_source_type(value: str | None) -> None:
    """`nl2sql` and `datamart` are reserved for their own pipelines' data_source_type.

    A RAG document (PDF upload, or a later metadata PATCH) must never be
    tagged with one, or it gets misclassified as a dataset by the
    `filter=nl2sql|datamart` grouping and the delete path despite having
    nothing queryable behind it.
    """
    if value and value.strip().lower() in RESERVED_DATA_SOURCE_TYPES:
        reserved = ", ".join(f"'{name}'" for name in sorted(RESERVED_DATA_SOURCE_TYPES))
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"source_type/data_source_type {reserved} are reserved for structured datasets.",
        )


def _no_qdrant_sync(data_source_type: str | None) -> dict:
    """Sync result for rows that have no vector index at all (nl2sql, datamart)."""
    return {"status": "skipped", "reason": f"{data_source_type}_no_qdrant"}


def _qdrant_skipped(data_source_type: str | None) -> dict:
    """Qdrant-sync result shaped like _sync_qdrant_* for rows that have no vector index."""
    return {"sync_status": "skipped", "reason": f"{data_source_type}_no_qdrant"}


def _datamart_http_error(exc: DatamartError) -> HTTPException:
    """Map a datamart failure to an HTTP error whose detail is safe to show an admin.

    Anything the admin can fix by changing the input (bad name, no such table,
    no access) is a 422; the datamart being off or unreachable is not their input.
    """
    if isinstance(exc, DatamartNotConfiguredError):
        code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif isinstance(exc, DatamartUnavailableError):
        code = status.HTTP_502_BAD_GATEWAY
    else:
        code = status.HTTP_422_UNPROCESSABLE_CONTENT
    return HTTPException(status_code=code, detail=exc.message)



def _conversation_admin_id(actor: AdminUser | None) -> str | None:
    """chat_sessions.admin_id와 같은 규칙의 관리자 ID.

    관리자 채팅 세션은 채팅 토큰의 admin_id(chat_admin_id 변환값)로 저장된다. SSO 아이디에
    ``-``, ``@``, ``.``이 있으면 원래 아이디와 값이 달라지므로, 대화 첨부 문서의 소유 확인도
    같은 변환값으로 비교해야 한다.
    """
    if actor is None or not actor.username:
        return None
    return chat_admin_id(actor.username)

class DocumentService:
    def __init__(
        self,
        repository: DocumentRepository | None = None,
        qdrant_client: QdrantDocumentClient | None = None,
        nl2sql_repository: NL2SQLDatasetRepository | None = None,
        datamart_inspect: Callable[[str], Awaitable[DatamartTable]] | None = None,
    ) -> None:
        self.repository = repository or DocumentRepository()
        self.qdrant_client = qdrant_client or qdrant_document_client
        self.nl2sql_repository = nl2sql_repository or NL2SQLDatasetRepository()
        self.datamart_inspect = datamart_inspect or inspect_table_async

    async def list_documents(
        self,
        db: AsyncSession,
        filters: DocumentFilters,
        actor: AdminUser | None = None,
    ) -> tuple[list[dict], int]:
        return await self.repository.list_documents(db, self._with_actor_scope(filters, actor))

    async def get_document_or_404(
        self,
        db: AsyncSession,
        document_id: UUID,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.repository.get_document(db, document_id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="문서를 찾을 수 없습니다.")
        if not self._can_access_organization(document.get("organization_code"), actor):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="문서를 찾을 수 없습니다.")
        if document.get("is_conversation"):
            conversation_id = document.get("conversation_id")
            admin_id = _conversation_admin_id(actor)
            if (
                not conversation_id
                or not admin_id
                or not await self.repository.is_conversation_owned_by_admin(
                    db,
                    conversation_id,
                    admin_id=admin_id,
                )
            ):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="문서를 찾을 수 없습니다.")
        return document

    async def update_document_metadata(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        updates: dict,
        actor: AdminUser | None = None,
    ) -> dict:
        existing = await self.get_document_or_404(db, document_id, actor)
        normalized = self._normalize_metadata_updates(updates)
        if not normalized:
            return await self.get_document_or_404(db, document_id, actor)

        await self.repository.update_document_metadata(db, document_id, normalized)
        # NL2SQL / datamart rows are never embedded in Qdrant, so there's nothing
        # to sync — attempting it would just be a doomed network call on every
        # dataset edit rather than a one-off degraded-path failure.
        if is_vectorless(existing.get("data_source_type")):
            qdrant_sync = _no_qdrant_sync(existing.get("data_source_type"))
        else:
            qdrant_sync = {"status": "skipped", "reason": "no_qdrant_payload"}
            qdrant_payload = {
                key: value
                for key, value in {
                    "document_title": normalized.get("document_title"),
                    "data_source_type": normalized.get("data_source_type")
                    if "data_source_type" in normalized
                    else None,
                    "access_scope": normalized.get("access_scope") if "access_scope" in normalized else None,
                }.items()
                if value is not None
            }
            if qdrant_payload:
                try:
                    qdrant_sync = {
                        "status": "completed",
                        **self.qdrant_client.set_document_metadata(document_id, qdrant_payload),
                    }
                except Exception as exc:  # pragma: no cover - network defensive path
                    qdrant_sync = {"status": "failed", "error": str(exc)}
        document = await self.get_document_or_404(db, document_id, actor)
        document["metadata_update_sync"] = qdrant_sync
        return document

    async def update_document_access_scope(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        access_scope: str,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        if document.get("is_conversation"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="대화 첨부 문서의 접근 범위는 이 API에서 변경할 수 없습니다.",
            )
        if document.get("status") == "deleted":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="삭제된 문서의 접근 범위는 변경할 수 없습니다.",
            )

        normalized_scope = self._normalize_access_scope(access_scope)
        previous_scope = "open" if document.get("access_scope") == "open" else "close"
        if normalized_scope == previous_scope:
            return {
                "document_id": document_id,
                "access_scope": normalized_scope,
                "is_conversation": False,
                "conversation_id": None,
                "qdrant_sync": {"status": "skipped", "reason": "access_scope_unchanged"},
            }

        if is_vectorless(document.get("data_source_type")):
            # Never embedded in Qdrant, so there's nothing to sync — and
            # without this, the open-path's "0 matched points" check below
            # would raise a "Qdrant 동기화 실패" error that has nothing to do
            # with the actual (nonexistent) problem for a dataset row.
            await self._commit_db_access_scope(db, document_id, normalized_scope)
            return {
                "document_id": document_id,
                "access_scope": normalized_scope,
                "is_conversation": False,
                "conversation_id": None,
                "qdrant_sync": _no_qdrant_sync(document.get("data_source_type")),
            }

        if normalized_scope == "open":
            # Never expose vectors before the authoritative DB scope commits.
            await self._commit_db_access_scope(db, document_id, "open")
            try:
                qdrant_result = self._set_qdrant_access_scope(document_id, "open")
            except HTTPException as qdrant_exc:
                try:
                    await self._commit_db_access_scope(db, document_id, "close")
                except HTTPException as compensation_exc:
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail="Qdrant 공개 전환과 DB 비공개 복구에 실패했습니다.",
                    ) from compensation_exc
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Qdrant 공개 전환에 실패하여 DB를 비공개로 복구했습니다.",
                ) from qdrant_exc
        else:
            # The serving boundary closes first and stays closed on DB failure.
            qdrant_result = self._set_qdrant_access_scope(document_id, "close")
            await self._commit_db_access_scope(db, document_id, "close")

        return {
            "document_id": document_id,
            "access_scope": normalized_scope,
            "is_conversation": False,
            "conversation_id": None,
            "qdrant_sync": {"status": "completed", **qdrant_result},
        }

    def _set_qdrant_access_scope(self, document_id: UUID, access_scope: str) -> dict:
        try:
            result = self.qdrant_client.set_document_metadata(
                document_id,
                {"access_scope": access_scope},
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Qdrant 접근 범위 동기화에 실패했습니다.",
            ) from exc
        operation_status = str(result.get("operation_status") or "").lower().rsplit(".", 1)[-1]
        if operation_status != "completed" or int(result.get("matched_points") or 0) <= 0:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Qdrant 접근 범위 동기화가 완료되지 않았습니다.",
            )
        return result

    async def _commit_db_access_scope(self, db: AsyncSession, document_id: UUID, access_scope: str) -> None:
        try:
            await self.repository.update_document_access_scope(
                db,
                document_id,
                access_scope=access_scope,
            )
            await db.commit()
        except Exception as db_exc:
            try:
                await db.rollback()
            except Exception:
                logger.exception("document_access_scope_db_rollback_failed document_id=%s", document_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="접근 범위 DB 저장에 실패했습니다.",
            ) from db_exc

    async def list_versions(self, db: AsyncSession, document_id: UUID, actor: AdminUser | None = None) -> list[dict]:
        await self.get_document_or_404(db, document_id, actor)
        versions = await self.repository.list_document_versions(db, document_id)
        return [
            self._version_response(version)
            for version in versions
            if self._can_access_organization(version.get("organization_code"), actor)
        ]

    async def list_chunks(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        page: int,
        page_size: int,
        actor: AdminUser | None = None,
    ) -> tuple[list[dict], int]:
        await self.get_document_or_404(db, document_id, actor)
        return await self.repository.list_chunks(db, document_id, page=page, page_size=page_size)

    async def get_stats(self, db: AsyncSession, actor: AdminUser | None = None) -> dict:
        return await self.repository.get_stats(db, self._with_actor_scope(DocumentFilters(), actor))

    async def start_upload(
        self,
        file: UploadFile,
        *,
        organization_code: str | None = None,
        actor: AdminUser | None = None,
        source_type: str | None = None,
        document_title: str | None = None,
        access_scope: str | None = None,
    ) -> dict:
        organization_code = self._resolve_write_organization_code(organization_code, actor)
        resolved_access_scope = self._normalize_access_scope(access_scope or "close")
        resolved_filename = file.filename or "unknown"

        if has_dataset_extension(file.filename):
            # CSV/XLSX -> NL2SQL dataset pipeline, independent of the RAG
            # process_document task (see app.tasks.nl2sql). source_type
            # ("관리자가 선택한 문서 출처 유형") has nowhere to go here since a
            # dataset's data_source_type is always fixed to 'nl2sql'. Upload
            # deliberately takes the same field set as the RAG path
            # (organization_code/access_scope/document_title) — description
            # is set afterward via PATCH, not at upload time, for both.
            file_path = await save_upload_file(file)
            result = dispatch_dataset_ingest(
                file_path=file_path,
                filename=resolved_filename,
                document_title=document_title or resolved_filename,
                access_scope=resolved_access_scope,
                organization_code=organization_code,
            )
        else:
            require_pdf_upload(file)
            _reject_reserved_data_source_type(source_type)
            file_path = await save_upload_file(file)
            result = dispatch_ingest(
                file_path=file_path,
                filename=resolved_filename,
                content_type=file.content_type or "application/octet-stream",
                organization_code=organization_code,
                source_type=source_type,
                document_title=document_title,
                access_scope=resolved_access_scope,
                is_conversation=False,
                conversation_id=None,
            )
        return {
            "job_id": result.id,
            "filename": file.filename,
            "content_type": file.content_type,
            "organization_code": organization_code,
            "status": "queued",
        }

    async def inspect_datamart_table(self, table_name: str) -> dict:
        """Check a datamart table and describe its columns. Writes nothing."""
        try:
            table = await self.datamart_inspect(table_name)
        except DatamartError as exc:
            raise _datamart_http_error(exc) from exc
        return {
            "database": table.database,
            "table_name": table.table_name,
            "columns": [
                {
                    "name": column.name,
                    "data_type": column.data_type,
                    "column_type": column.column_type,
                    "nullable": column.nullable,
                    "comment": column.comment,
                }
                for column in table.columns
            ],
            "column_list": format_column_list(table.columns),
        }

    async def register_datamart_table(
        self,
        db: AsyncSession,
        *,
        table_name: str,
        document_title: str | None = None,
        access_scope: str | None = None,
        column_list: str | None = None,
        description: str | None = None,
        organization_code: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        """Register a datamart table as a document, like an NL2SQL dataset without a file.

        The table is checked again here instead of trusting what the screen
        showed after its own validation call. Nothing is copied: the row only
        records which datamart table to query and how its columns are described.
        """
        organization_code = self._resolve_write_organization_code(organization_code, actor)
        resolved_access_scope = self._normalize_access_scope(access_scope or "close")
        inspected = await self.inspect_datamart_table(table_name)

        registered_table = inspected["table_name"]
        title = " ".join((document_title or "").split()) or registered_table
        resolved_column_list = (column_list or "").strip() or inspected["column_list"]
        resolved_description = (description or "").strip() or None
        source_path = f"datamart://{inspected['database']}/{registered_table}"

        document_id = uuid4()
        created = await self.repository.create_datamart_document(
            db,
            document_id=document_id,
            document_title=title,
            table_name=registered_table,
            column_list=resolved_column_list,
            description=resolved_description,
            access_scope=resolved_access_scope,
            organization_code=organization_code,
            source_path=source_path,
        )
        if not created:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="이미 등록된 데이터마트 테이블입니다.",
            )
        return {
            "document_id": document_id,
            "document_title": title,
            "data_source_type": DATAMART,
            "table_name": registered_table,
            "source_path": source_path,
            "access_scope": resolved_access_scope,
            "organization_code": organization_code,
            "status": "indexed",
            "column_list": resolved_column_list,
            "description": resolved_description,
        }

    async def start_batch_upload(
        self,
        files: list[UploadFile],
        *,
        organization_code: str | None = None,
        actor: AdminUser | None = None,
        access_scope: str | None = None,
    ) -> dict:
        for file in files:
            require_pdf_upload(file)
        organization_code = self._resolve_write_organization_code(organization_code, actor)
        resolved_access_scope = self._normalize_access_scope(access_scope or "close")
        file_entries = []
        for file in files:
            file_path = await save_upload_file(file)
            file_entries.append(
                {
                    "file_path": file_path,
                    "filename": file.filename or "unknown",
                    "content_type": file.content_type or "application/octet-stream",
                    "organization_code": organization_code,
                    "access_scope": resolved_access_scope,
                    "is_conversation": False,
                    "conversation_id": None,
                }
            )
        result = dispatch_batch_ingest(file_entries=file_entries)
        return {
            "job_id": result.id,
            "total_files": len(file_entries),
            "organization_code": organization_code,
            "status": "queued",
        }

    def start_manifest_batch(
        self,
        items: list[dict],
        *,
        organization_code: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        if any(
            not is_pdf_object_reference(
                filename=item.get("filename"),
                object_key=item.get("object_key"),
            )
            for item in items
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Manifest filenames and object keys must use the .pdf extension.",
            )
        organization_code = self._resolve_write_organization_code(organization_code, actor)
        items = [
            {
                **item,
                "organization_code": organization_code,
                "access_scope": self._normalize_access_scope(item.get("access_scope") or "close"),
                "is_conversation": False,
                "conversation_id": None,
            }
            for item in items
        ]
        result = dispatch_batch_ingest(file_entries=items)
        return {
            "job_id": result.id,
            "total_files": len(items),
            "status": "queued",
            "source": "manifest",
            "organization_code": organization_code,
        }

    async def start_parse_preview(
        self,
        file: UploadFile,
        *,
        organization_code: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        require_pdf_upload(file)
        organization_code = self._resolve_write_organization_code(organization_code, actor)
        file_path = await save_upload_file(file)
        result = dispatch_parse_preview(
            file_path=file_path,
            filename=file.filename or "unknown",
            content_type=file.content_type or "application/octet-stream",
            organization_code=organization_code,
        )
        return {
            "job_id": result.id,
            "filename": file.filename,
            "content_type": file.content_type,
            "organization_code": organization_code,
            "status": "queued",
        }

    def get_job_status(self, job_id: str) -> dict:
        status_info = get_job_status(job_id)
        progress = get_task_progress(job_id)
        if progress:
            status_info["progress"] = progress
        return status_info

    def get_batch_status(self, job_id: str) -> dict:
        return get_batch_status(job_id)

    def get_parse_preview(self, job_id: str) -> dict:
        status_info = get_task_status(job_id)
        progress = get_task_progress(job_id)
        if progress:
            status_info["progress"] = progress
        return status_info

    async def build_download_url(self, db: AsyncSession, document_id: UUID, actor: AdminUser | None = None) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        if document.get("data_source_type") == DATAMART:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="데이터마트 문서는 원본 파일이 없어 다운로드할 수 없습니다.",
            )
        object_key = document.get("object_key")
        if not object_key:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="원본 object_key가 없어 다운로드 URL을 만들 수 없습니다.",
            )
        filename = document.get("document_title")
        return {
            "document_id": document_id,
            "object_key": object_key,
            "download_url": generate_presigned_download_url(
                object_key=object_key,
                filename=filename,
                expires_in=settings.document_download_expires_seconds,
            ),
            "expires_in_seconds": settings.document_download_expires_seconds,
            "presigned": True,
        }

    async def reindex_document(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        if document.get("data_source_type") == DATAMART:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="데이터마트 문서는 색인하지 않으므로 재색인 대상이 아닙니다.",
            )
        object_key = document.get("object_key")
        if not object_key:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="원본 object_key가 없어 재색인할 수 없습니다.",
            )
        result = dispatch_ingest_object(
            object_key=object_key,
            filename=_source_filename_for_reindex(document),
            content_type=_content_type_for_reindex(document),
            checksum=document.get("checksum"),
            organization_code=document.get("organization_code"),
            data_source_id=document.get("data_source_id"),
            data_source_type=document.get("data_source_type"),
            document_title=document.get("document_title"),
            access_scope=document.get("access_scope"),
            is_conversation=bool(document.get("is_conversation")),
            conversation_id=(str(document["conversation_id"]) if document.get("conversation_id") else None),
        )
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="reindex",
            status="queued",
            requested_by=requested_by,
            job_id=result.id,
            reason=reason,
            metadata={
                "object_key": object_key,
                "checksum": document.get("checksum"),
                "source": "rustfs",
                "qdrant_sync": "worker_upsert",
            },
        )

    async def disable_document(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        await self.repository.update_document_status(db, document_id, status="disabled")
        if document.get("data_source_type") == DATAMART:
            qdrant_result = _qdrant_skipped(DATAMART)
        else:
            qdrant_result = self._sync_qdrant_search_state(
                document_id,
                search_active=False,
                status="disabled",
            )
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="logical_delete",
            status="completed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "previous_status": document.get("status"),
                "rustfs_retained": True,
                "qdrant_sync": qdrant_result["sync_status"],
                "qdrant": qdrant_result,
            },
        )

    async def reconcile_document(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        document_status = document.get("status") or "indexed"
        search_active = document_status not in {"disabled", "deleted", "inactive"}
        qdrant_status = "indexed" if search_active else "disabled"
        if document.get("data_source_type") == DATAMART:
            # No vector index, so nothing can be out of step: not a failure.
            qdrant_result = _qdrant_skipped(DATAMART)
        else:
            qdrant_result = self._sync_qdrant_metadata(
                document_id,
                self._qdrant_access_payload(
                    document,
                    search_active=search_active,
                    status=qdrant_status,
                ),
            )
        action_status = "completed" if qdrant_result["sync_status"] in {"completed", "skipped"} else "failed"
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="reconcile",
            status=action_status,
            requested_by=requested_by,
            reason=reason,
            metadata={
                "document_status": document_status,
                "target_search_active": search_active,
                "target_qdrant_status": qdrant_status,
                "qdrant_sync": qdrant_result["sync_status"],
                "qdrant": qdrant_result,
            },
        )

    async def restore_document(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        previous_status = document.get("status")
        if previous_status == "deleted":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="물리 삭제 또는 tombstone 처리된 문서는 복구할 수 없습니다.",
            )
        await self.repository.update_document_status(db, document_id, status="indexed")
        if document.get("data_source_type") == DATAMART:
            qdrant_result = _qdrant_skipped(DATAMART)
        else:
            qdrant_result = self._sync_qdrant_metadata(
                document_id,
                self._qdrant_access_payload(
                    document,
                    search_active=True,
                    status="indexed",
                ),
            )
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="restore",
            status="completed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "previous_status": previous_status,
                "restored_status": "indexed",
                "target_search_active": True,
                "qdrant_sync": qdrant_result["sync_status"],
                "qdrant": qdrant_result,
            },
        )

    async def physical_delete_document(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        document = await self.get_document_or_404(db, document_id, actor)
        if document.get("data_source_type") == DATAMART:
            return await self._physical_delete_datamart(
                db, document_id, requested_by=requested_by, reason=reason
            )
        if document.get("data_source_type") == NL2SQL:
            return await self._physical_delete_nl2sql_dataset(
                db, document_id, document, requested_by=requested_by, reason=reason
            )
        qdrant_result = self._delete_qdrant_points(document_id)
        if qdrant_result["sync_status"] != "completed":
            return await self.repository.create_document_action(
                db,
                document_id=document_id,
                action_type="physical_delete",
                status="failed",
                requested_by=requested_by,
                reason=reason,
                metadata={
                    "previous_status": document.get("status"),
                    "qdrant_delete": qdrant_result,
                    "rustfs_delete": {"sync_status": "skipped", "reason": "qdrant_delete_failed"},
                    "postgres_tombstone": "skipped",
                },
            )

        rustfs_result = self._delete_rustfs_object(document.get("object_key"))
        if rustfs_result["sync_status"] != "completed":
            return await self.repository.create_document_action(
                db,
                document_id=document_id,
                action_type="physical_delete",
                status="failed",
                requested_by=requested_by,
                reason=reason,
                metadata={
                    "previous_status": document.get("status"),
                    "qdrant_delete": qdrant_result,
                    "rustfs_delete": rustfs_result,
                    "postgres_tombstone": "skipped",
                },
            )

        deleted_chunks = await self.repository.delete_document_chunks(db, document_id)
        await self.repository.update_document_status(db, document_id, status="deleted")
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="physical_delete",
            status="completed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "previous_status": document.get("status"),
                "deleted_chunks": deleted_chunks,
                "qdrant_delete": qdrant_result,
                "rustfs_delete": rustfs_result,
                "postgres_tombstone": "deleted",
            },
        )

    async def _physical_delete_datamart(
        self,
        db: AsyncSession,
        document_id: UUID,
        *,
        requested_by: str | None,
        reason: str | None,
    ) -> dict:
        """Datamart "영구삭제": drop only the registration, never the data.

        The table behind a datamart document belongs to the external datamart
        and is read-only for us, so this must not reach the NL2SQL dataset
        delete (which drops a physical table) nor the RAG path (Qdrant,
        RustFS, chunks) — a datamart row has none of those. It is a plain
        metadata-row delete; re-registering the table restores it.
        """
        deleted = await self.repository.delete_datamart_document(db, document_id)
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="physical_delete",
            status="completed" if deleted else "failed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "table_name": deleted["table_name"] if deleted else None,
                "external_table_dropped": False,
                "postgres_tombstone": "row_deleted" if deleted else "skipped",
            },
        )

    async def _physical_delete_nl2sql_dataset(
        self,
        db: AsyncSession,
        document_id: UUID,
        document: dict,
        *,
        requested_by: str | None,
        reason: str | None,
    ) -> dict:
        """NL2SQL's "영구삭제" — always was and stays a hard delete.

        Unlike RAG (soft-delete tombstone kept for chat-api's 410-vs-404
        citation UX — no equivalent exists for datasets), there's no
        intermediate state: this drops the physical table and removes the
        ingest.documents row in one transaction, exactly what
        DELETE /nl2sql-datasets/{id} always did.

        RustFS cleanup goes first (external system before the point of no
        return) — since the RustFS-retained original was only added
        recently, dropping the table before confirming that succeeded would
        risk leaking it with no dataset left to retry the delete against.

        A row with no object_key at all (predates the RustFS integration —
        shouldn't exist going forward, but did for a while) has nothing to
        clean up there, so "skipped" is fine to proceed on; only a genuine
        deletion failure blocks the drop.
        """
        rustfs_result = self._delete_rustfs_object(document.get("object_key"))
        if rustfs_result["sync_status"] == "failed":
            return await self.repository.create_document_action(
                db,
                document_id=document_id,
                action_type="physical_delete",
                status="failed",
                requested_by=requested_by,
                reason=reason,
                metadata={"rustfs_delete": rustfs_result, "table_dropped": False},
            )

        table_name = await self.nl2sql_repository.delete_dataset(db, document_id)
        return await self.repository.create_document_action(
            db,
            document_id=document_id,
            action_type="physical_delete",
            status="completed" if table_name else "failed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "table_name": table_name,
                "rustfs_delete": rustfs_result,
                "postgres_tombstone": "row_deleted",
            },
        )

    async def activate_document_version(
        self,
        db: AsyncSession,
        document_id: UUID,
        version_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        versions = await self._get_versions_or_404(db, document_id, version_id, actor)
        target = self._find_version(versions, version_id)
        if target.get("status") == "deleted":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="삭제된 버전은 활성화할 수 없습니다.",
            )

        updated_versions = []
        for version in versions:
            current_version_id = version["version_id"]
            if version.get("status") == "deleted":
                continue
            is_target = current_version_id == version_id
            next_status = "indexed" if is_target else "superseded"
            await self.repository.update_document_status(db, current_version_id, status=next_status)
            qdrant_result = self._sync_qdrant_search_state(
                current_version_id,
                search_active=is_target,
                status=next_status,
            )
            updated_versions.append(
                {
                    "version_id": str(current_version_id),
                    "previous_status": version.get("status"),
                    "next_status": next_status,
                    "qdrant_sync": qdrant_result["sync_status"],
                    "qdrant": qdrant_result,
                }
            )

        return await self.repository.create_document_action(
            db,
            document_id=version_id,
            action_type="version_activate",
            status="completed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "logical_document_id": str(document_id),
                "activated_version_id": str(version_id),
                "updated_versions": updated_versions,
            },
        )

    async def delete_document_version(
        self,
        db: AsyncSession,
        document_id: UUID,
        version_id: UUID,
        *,
        requested_by: str | None = None,
        reason: str | None = None,
        actor: AdminUser | None = None,
    ) -> dict:
        versions = await self._get_versions_or_404(db, document_id, version_id, actor)
        target = self._find_version(versions, version_id)
        previous_status = target.get("status")
        if previous_status == "deleted":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="이미 물리 삭제된 버전입니다.",
            )
        if previous_status == "indexed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="현재 활성 버전은 삭제할 수 없습니다. 다른 버전을 먼저 활성화하세요.",
            )

        await self.repository.update_document_status(db, version_id, status="disabled")
        qdrant_result = self._sync_qdrant_search_state(
            version_id,
            search_active=False,
            status="disabled",
        )
        return await self.repository.create_document_action(
            db,
            document_id=version_id,
            action_type="version_delete",
            status="completed",
            requested_by=requested_by,
            reason=reason,
            metadata={
                "logical_document_id": str(document_id),
                "version_id": str(version_id),
                "previous_status": previous_status,
                "next_status": "disabled",
                "rustfs_retained": True,
                "qdrant_sync": qdrant_result["sync_status"],
                "qdrant": qdrant_result,
            },
        )

    def _sync_qdrant_search_state(self, document_id: UUID, *, search_active: bool, status: str) -> dict:
        try:
            result = self.qdrant_client.set_document_search_state(
                document_id,
                search_active=search_active,
                status=status,
            )
            result["sync_status"] = "completed"
            return result
        except Exception as exc:
            return {
                "document_id": str(document_id),
                "search_active": search_active,
                "status": status,
                "sync_status": "failed",
                "error": str(exc),
            }

    def _sync_qdrant_metadata(self, document_id: UUID, payload: dict) -> dict:
        try:
            result = self.qdrant_client.set_document_metadata(document_id, payload)
            result["sync_status"] = "completed"
            return result
        except Exception as exc:
            return {
                "document_id": str(document_id),
                "payload_keys": sorted(payload.keys()),
                "sync_status": "failed",
                "error": str(exc),
            }

    def _delete_qdrant_points(self, document_id: UUID) -> dict:
        try:
            result = self.qdrant_client.delete_document_points(document_id)
            result["sync_status"] = "completed"
            return result
        except Exception as exc:
            return {
                "document_id": str(document_id),
                "sync_status": "failed",
                "error": str(exc),
            }

    @staticmethod
    def _delete_rustfs_object(object_key: str | None) -> dict:
        if not object_key:
            return {"sync_status": "skipped", "reason": "missing_object_key"}
        try:
            result = delete_object(object_key=object_key)
            result["sync_status"] = "completed"
            return result
        except Exception as exc:
            return {
                "object_key": object_key,
                "sync_status": "failed",
                "error": str(exc),
            }

    async def _get_versions_or_404(
        self,
        db: AsyncSession,
        document_id: UUID,
        version_id: UUID,
        actor: AdminUser | None = None,
    ) -> list[dict]:
        await self.get_document_or_404(db, document_id, actor)
        versions = await self.repository.list_document_versions(db, document_id)
        if not versions:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="문서 버전을 찾을 수 없습니다.")
        self._find_version(versions, version_id)
        return versions

    def _with_actor_scope(self, filters: DocumentFilters, actor: AdminUser | None) -> DocumentFilters:
        conversation_admin_id = _conversation_admin_id(actor)
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return DocumentFilters(
                q=filters.q,
                status=filters.status,
                data_source_type=filters.data_source_type,
                filter=filters.filter,
                access_scope=filters.access_scope,
                is_conversation=filters.is_conversation,
                conversation_id=filters.conversation_id,
                conversation_admin_id=conversation_admin_id,
                organization_code=filters.organization_code,
                allowed_organization_codes=filters.allowed_organization_codes,
                page=filters.page,
                page_size=filters.page_size,
            )
        allowed_codes = actor.organization_codes
        organization_code = filters.organization_code
        if organization_code and organization_code not in allowed_codes:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization scope is not allowed")
        return DocumentFilters(
            q=filters.q,
            status=filters.status,
            data_source_type=filters.data_source_type,
            filter=filters.filter,
            access_scope=filters.access_scope,
            is_conversation=filters.is_conversation,
            conversation_id=filters.conversation_id,
            conversation_admin_id=conversation_admin_id,
            organization_code=organization_code,
            allowed_organization_codes=allowed_codes,
            page=filters.page,
            page_size=filters.page_size,
        )

    def _resolve_write_organization_code(self, organization_code: str | None, actor: AdminUser | None) -> str | None:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return organization_code
        if organization_code:
            if organization_code not in actor.organization_codes:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization scope is not allowed")
            return organization_code
        if len(actor.organization_codes) == 1:
            return actor.organization_codes[0]
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="organization_code is required")

    @staticmethod
    def _normalize_metadata_updates(updates: dict) -> dict:
        normalized = {}
        if "document_title" in updates and updates["document_title"] is not None:
            title = " ".join(str(updates["document_title"]).strip().split())
            if not title:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="document_title is empty")
            normalized["document_title"] = title
        if "data_source_type" in updates:
            value = updates.get("data_source_type")
            normalized_value = " ".join(str(value).strip().split()) if value is not None else None
            if normalized_value == "":
                normalized_value = None
            _reject_reserved_data_source_type(normalized_value)
            normalized["data_source_type"] = normalized_value
        if "description" in updates:
            # Overwritten outright, including with an explicit None to clear it.
            normalized["description"] = updates["description"]
        if "column_list" in updates:
            # Overwritten outright, including with an explicit None to clear it.
            normalized["column_list"] = updates["column_list"]
        return normalized

    @staticmethod
    def _normalize_access_scope(value: str | None) -> str:
        if value is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="access_scope is required when provided",
            )
        normalized = " ".join(str(value).strip().split()).lower()
        if not normalized:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="access_scope is empty")
        if normalized not in DOCUMENT_ACCESS_SCOPES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unsupported access_scope: {value}",
            )
        return normalized

    def _can_access_organization(self, organization_code: str | None, actor: AdminUser | None) -> bool:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return True
        return bool(organization_code and organization_code in actor.organization_codes)

    @staticmethod
    def _qdrant_access_payload(
        document: dict,
        *,
        search_active: bool,
        status: str,
    ) -> dict:
        return {
            "access_scope": document.get("access_scope"),
            "is_conversation": bool(document.get("is_conversation")),
            "conversation_id": (str(document["conversation_id"]) if document.get("conversation_id") else None),
            "search_active": search_active,
            "status": status,
        }

    @staticmethod
    def _find_version(versions: list[dict], version_id: UUID) -> dict:
        for version in versions:
            if version.get("version_id") == version_id:
                return version
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="문서 버전을 찾을 수 없습니다.")

    @staticmethod
    def _version_response(version: dict) -> dict:
        return {
            **version,
            "is_active": version.get("status") == "indexed",
        }


document_service = DocumentService()


def _source_filename_for_reindex(document: dict) -> str:
    for key in ("object_key", "source_path", "document_title"):
        value = document.get(key)
        if not value:
            continue
        filename = PurePosixPath(str(value)).name
        if filename:
            return filename
    return "unknown"


def _content_type_for_reindex(document: dict) -> str:
    filename = _source_filename_for_reindex(document)
    guessed_type, _ = mimetypes.guess_type(filename)
    if guessed_type:
        return guessed_type

    source_type = str(document.get("source_type") or "").strip().lower().lstrip(".")
    if source_type:
        guessed_type, _ = mimetypes.guess_type(f"source.{source_type}")
        if guessed_type:
            return guessed_type
    return "application/octet-stream"
