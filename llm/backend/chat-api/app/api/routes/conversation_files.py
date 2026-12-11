from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from common.auth import CurrentUser
from common.errors import AppError, NotFoundError
from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import _is_admin, ensure_session_owned, get_current_user
from app.config import settings
from app.database import get_db, get_redis
from app.models import ChatSession
from app.worker_client import (
    dispatch_delete_conversation_file,
    dispatch_ingest_documents_serial,
    get_ingest_job_status,
)

router = APIRouter()

_CHUNK_SIZE = 1024 * 1024
DOCUMENT_SESSION_TYPE = "DOCUMENT"


class ConversationFileUploadResponse(BaseModel):
    job_id: str
    conversation_id: UUID
    status: Literal["queued"]
    total_files: int


class ConversationFileJobStatusResponse(BaseModel):
    job_id: str
    conversation_id: UUID
    status: str
    progress: int | None = None
    message: str | None = None
    result: dict[str, Any] | None = None
    error: str | None = None


class ConversationFileDeleteResponse(BaseModel):
    job_id: str
    conversation_id: UUID
    document_id: UUID
    status: Literal["delete_queued"]


class ConversationFileListItem(BaseModel):
    document_id: UUID
    filename: str
    status: str | None = None
    access_scope: Literal["open", "close"]
    is_conversation: bool
    conversation_id: UUID


class ConversationFileListResponse(BaseModel):
    files: list[ConversationFileListItem]
    total: int


@dataclass(slots=True)
class SavedUpload:
    file_path: str
    filename: str
    content_type: str
    size: int

    def to_ingest_kwargs(self, *, conversation_id: UUID, user_id: str, access_scope: str) -> dict:
        conversation_id_value = str(conversation_id)
        return {
            "file_path": self.file_path,
            "filename": self.filename,
            "content_type": self.content_type,
            "data_source_type": "chat_upload",
            "document_title": self.filename,
            "access_scope": access_scope,
            "is_conversation": True,
            "conversation_id": conversation_id_value,
            "parser_metadata": {
                "conversation_id": conversation_id_value,
                "session_type": DOCUMENT_SESSION_TYPE,
                "user_id": user_id,
            },
        }


@router.post(
    "/{conversation_id}/files",
    response_model=ConversationFileUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_conversation_files(
    conversation_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
    user: Annotated[CurrentUser, Depends(get_current_user)],
    files: Annotated[
        list[UploadFile],
        File(
            description="업로드할 사용자 문서 목록",
            json_schema_extra={"items": {"type": "string", "format": "binary"}},
        ),
    ],
    access_scope: Annotated[
        str | None,
        Form(description="관리자 첨부 문서 공개 범위: open | close (기본 close). 익명 사용자는 open 고정"),
    ] = None,
) -> ConversationFileUploadResponse:
    """Accept user files for a conversation and enqueue serial ingest tasks."""
    await ensure_session_owned(conversation_id, db=db, user=user)
    await _ensure_document_session(conversation_id, db)
    resolved_access_scope = _resolve_conversation_access_scope(user, access_scope)
    upload_files = _validate_file_list(files)
    existing_count = await _count_conversation_files(conversation_id=conversation_id, db=db)
    if existing_count + len(upload_files) > settings.chat_upload_max_files:
        raise AppError(
            f"채팅방 파일 한도 초과: 최대 {settings.chat_upload_max_files}개까지 업로드할 수 있습니다.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    saved_files: list[SavedUpload] = []
    total_size = 0

    try:
        for upload in upload_files:
            saved = await _save_upload(upload, current_total_size=total_size)
            saved_files.append(saved)
            total_size += saved.size
    except Exception:
        _remove_saved_files(saved_files)
        raise

    job_id = str(uuid4())
    try:
        await _bind_ingest_job(redis, job_id=job_id, conversation_id=conversation_id)
        dispatch_ingest_documents_serial(
            [
                saved.to_ingest_kwargs(
                    conversation_id=conversation_id,
                    user_id=user.user_id,
                    access_scope=resolved_access_scope,
                )
                for saved in saved_files
            ],
            task_id=job_id,
        )
    except Exception:
        with contextlib.suppress(Exception):
            await redis.delete(_ingest_job_key(job_id))
        _remove_saved_files(saved_files)
        raise

    return ConversationFileUploadResponse(
        job_id=job_id,
        conversation_id=conversation_id,
        status="queued",
        total_files=len(saved_files),
    )


def _resolve_conversation_access_scope(user: CurrentUser, requested_scope: str | None) -> str:
    normalized = (requested_scope or "").strip().lower()
    if requested_scope is not None and normalized not in {"open", "close"}:
        raise AppError(
            "access_scope must be either 'open' or 'close'",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    if not _is_admin(user):
        return "open"

    return normalized or "close"


@router.get(
    "/{conversation_id}/files/jobs/{job_id}",
    response_model=ConversationFileJobStatusResponse,
)
async def get_conversation_file_job_status(
    conversation_id: UUID,
    job_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ConversationFileJobStatusResponse:
    """Return minimal Celery/Redis status for an uploaded conversation file job."""
    await ensure_session_owned(conversation_id, db=db, user=user)
    await _ensure_ingest_job_owned(redis, job_id=job_id, conversation_id=conversation_id)
    job_status = get_ingest_job_status(job_id)
    result = job_status.get("result")
    if isinstance(result, dict) and result.get("conversation_id") not in {None, str(conversation_id)}:
        raise NotFoundError("Conversation file job", job_id)
    return ConversationFileJobStatusResponse(
        conversation_id=conversation_id,
        **job_status,
    )


@router.get(
    "/{conversation_id}/files",
    response_model=ConversationFileListResponse,
)
async def list_conversation_files(
    conversation_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ConversationFileListResponse:
    """Return all non-deleted files uploaded to this conversation."""
    await ensure_session_owned(conversation_id, db=db, user=user)
    rows = await _list_conversation_files(conversation_id=conversation_id, db=db)
    items = [ConversationFileListItem(**row) for row in rows]
    return ConversationFileListResponse(files=items, total=len(items))


@router.delete(
    "/{conversation_id}/files/{document_id}",
    response_model=ConversationFileDeleteResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def delete_conversation_file(
    conversation_id: UUID,
    document_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ConversationFileDeleteResponse:
    """Queue physical cleanup for a user-uploaded document in this conversation."""
    await ensure_session_owned(conversation_id, db=db, user=user)
    await _ensure_document_session(conversation_id, db)
    await _get_conversation_file_document_or_404(
        conversation_id=conversation_id,
        document_id=document_id,
        db=db,
    )
    result = dispatch_delete_conversation_file(
        document_id=str(document_id),
        conversation_id=str(conversation_id),
        # Route-level conversation ownership + tenant/document linkage is the
        # authority. Do not reintroduce the legacy parser_metadata.user_id
        # dependency in the worker lookup (notably for an admin_id whose
        # internal Keycloak subject was re-provisioned).
        user_id=None,
    )
    return ConversationFileDeleteResponse(
        job_id=str(result.id),
        conversation_id=conversation_id,
        document_id=document_id,
        status="delete_queued",
    )


def _validate_file_list(files: list[UploadFile]) -> list[UploadFile]:
    if not files:
        raise AppError("No files uploaded", status_code=status.HTTP_400_BAD_REQUEST)
    if len(files) > settings.chat_upload_max_files:
        raise AppError(
            f"Too many files: max {settings.chat_upload_max_files}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    # Validate the complete batch before creating files or an ingest job. The
    # worker remains responsible for verifying that a .pdf contains real PDF
    # data; multipart MIME values are only client-provided hints.
    for upload in files:
        _validated_filename(upload)
    return files


def _validated_filename(file: UploadFile) -> str:
    filename = Path(file.filename or "").name
    if not filename:
        raise AppError("Uploaded file must have a filename", status_code=status.HTTP_400_BAD_REQUEST)

    extension = Path(filename).suffix.lower().lstrip(".")
    if extension not in settings.chat_upload_allowed_extensions:
        raise AppError(
            f"Unsupported file extension: {extension or 'none'}",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    return filename


async def _save_upload(file: UploadFile, *, current_total_size: int) -> SavedUpload:
    filename = _validated_filename(file)
    suffix = Path(filename).suffix.lower()
    upload_dir = Path(settings.chat_upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_path = upload_dir / f"{uuid4().hex}{suffix}"
    size = 0

    try:
        with file_path.open("wb") as fp:
            while chunk := await file.read(_CHUNK_SIZE):
                size += len(chunk)
                if size > settings.chat_upload_max_file_size_bytes:
                    raise AppError(
                        f"File too large: max {settings.chat_upload_max_file_size_mb}MB",
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    )
                if current_total_size + size > settings.chat_upload_max_total_size_bytes:
                    raise AppError(
                        f"Upload request too large: max {settings.chat_upload_max_total_size_mb}MB",
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    )
                fp.write(chunk)
        if size == 0:
            raise AppError("Empty files are not allowed", status_code=status.HTTP_400_BAD_REQUEST)
    except Exception:
        file_path.unlink(missing_ok=True)
        raise

    return SavedUpload(
        file_path=str(file_path),
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        size=size,
    )


def _remove_saved_files(saved_files: list[SavedUpload]) -> None:
    for saved in saved_files:
        Path(saved.file_path).unlink(missing_ok=True)


async def _ensure_document_session(conversation_id: UUID, db: AsyncSession) -> None:
    session = await db.get(ChatSession, conversation_id)
    if session is None:
        return
    if (session.session_type or "CONVERSATION").upper() != DOCUMENT_SESSION_TYPE:
        raise AppError(
            "Files can only be uploaded to DOCUMENT conversations",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


async def _get_conversation_file_document_or_404(
    *,
    conversation_id: UUID,
    document_id: UUID,
    db: AsyncSession,
) -> dict[str, Any]:
    result = await db.execute(
        text(
            """
            SELECT
                document_id,
                document_title,
                object_key,
                status,
                access_scope,
                is_conversation,
                conversation_id
            FROM ingest.documents
            WHERE document_id = :document_id
              AND data_source_type = 'chat_upload'
              AND status IS DISTINCT FROM 'deleted'
              AND is_conversation IS TRUE
              AND conversation_id = CAST(:conversation_id AS UUID)
              AND tenant_id = :tenant_id
            LIMIT 1
            """
        ),
        {
            "document_id": document_id,
            "conversation_id": str(conversation_id),
            "tenant_id": settings.tenant_id,
        },
    )
    row = result.mappings().first()
    if row is None:
        raise NotFoundError("Conversation file", str(document_id))
    return dict(row)


async def _list_conversation_files(
    *,
    conversation_id: UUID,
    db: AsyncSession,
) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            """
            SELECT
                document_id,
                document_title AS filename,
                status,
                access_scope,
                is_conversation,
                conversation_id
            FROM ingest.documents
            WHERE data_source_type = 'chat_upload'
              AND status IS DISTINCT FROM 'deleted'
              AND is_conversation IS TRUE
              AND conversation_id = CAST(:conversation_id AS UUID)
              AND tenant_id = :tenant_id
            ORDER BY indexed_at ASC
            """
        ),
        {
            "conversation_id": str(conversation_id),
            "tenant_id": settings.tenant_id,
        },
    )
    return [dict(row) for row in result.mappings().all()]


async def _count_conversation_files(
    *,
    conversation_id: UUID,
    db: AsyncSession,
) -> int:
    result = await db.execute(
        text(
            """
            SELECT COUNT(*) AS cnt
            FROM ingest.documents
            WHERE data_source_type = 'chat_upload'
              AND status IS DISTINCT FROM 'deleted'
              AND is_conversation IS TRUE
              AND conversation_id = CAST(:conversation_id AS UUID)
              AND tenant_id = :tenant_id
            """
        ),
        {"conversation_id": str(conversation_id), "tenant_id": settings.tenant_id},
    )
    return result.scalar() or 0


def _ingest_job_key(job_id: str) -> str:
    return f"chat:conversation-file-job:{job_id}"


async def _bind_ingest_job(redis: Redis, *, job_id: str, conversation_id: UUID) -> None:
    await redis.set(
        _ingest_job_key(job_id),
        str(conversation_id),
        ex=settings.chat_ingest_job_ttl_seconds,
    )


async def _ensure_ingest_job_owned(redis: Redis, *, job_id: str, conversation_id: UUID) -> None:
    bound_conversation_id = await redis.get(_ingest_job_key(job_id))
    if bound_conversation_id != str(conversation_id):
        raise NotFoundError("Conversation file job", job_id)
