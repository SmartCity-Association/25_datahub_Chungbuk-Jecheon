from __future__ import annotations

from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from common.auth import CurrentUser
from common.errors import NotFoundError
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import _is_admin, ensure_session_owned, get_current_user
from app.config import settings
from app.database import get_db
from app.services.object_storage import get_object_body

router = APIRouter()


async def _get_document_or_404(db: AsyncSession, document_id: UUID) -> dict:
    result = await db.execute(
        text("""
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
              AND tenant_id = :tenant_id
        """),
        {"document_id": document_id, "tenant_id": settings.tenant_id},
    )
    row = result.mappings().first()
    if row is None:
        raise HTTPException(status_code=404, detail="문서를 찾을 수 없습니다.")
    return dict(row)


@router.get("/{document_id}/download")
async def download_document(
    document_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> StreamingResponse:
    document = await _get_document_or_404(db, document_id)

    if document.get("is_conversation") is True:
        conversation_id = document.get("conversation_id")
        if conversation_id is None:
            raise NotFoundError("Document", str(document_id))
        await ensure_session_owned(UUID(str(conversation_id)), db=db, user=user)
    elif document.get("access_scope") != "open" and not _is_admin(user):
        raise NotFoundError("Document", str(document_id))

    if document.get("status") == "deleted":
        raise HTTPException(status_code=410, detail="삭제된 파일입니다.")

    object_key = document["object_key"]

    if not object_key:
        raise HTTPException(status_code=409, detail="원본 파일이 존재하지 않습니다.")

    filename = document.get("document_title") or "document"

    body = get_object_body(object_key=object_key)

    return StreamingResponse(
        body.iter_chunks(chunk_size=1024 * 1024),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
