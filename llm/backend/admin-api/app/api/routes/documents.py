from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Path, Query, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.datasource_ingest import BatchManifestRequest, _manifest_item_to_file_entry
from app.database import get_db
from app.repositories.documents import DocumentFilters
from app.schemas.document import (
    DatamartRegisterRequest,
    DatamartRegisterResponse,
    DatamartValidateRequest,
    DatamartValidateResponse,
    DocumentAccessScopeUpdateRequest,
    DocumentAccessScopeUpdateResponse,
    DocumentActionRequest,
    DocumentActionResponse,
    DocumentChunkListResponse,
    DocumentDetailResponse,
    DocumentDownloadUrlResponse,
    DocumentListResponse,
    DocumentPhysicalDeleteRequest,
    DocumentStatsResponse,
    DocumentUpdateRequest,
    DocumentVersionListResponse,
    IngestJobResponse,
)
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.audit_logs import audit_log_service
from app.services.documents import document_service

router = APIRouter()
ReadDocumentsUser = Annotated[
    AdminUser,
    Depends(require_admin_roles("viewer", "member", "admin", "owner", "super_admin")),
]
WriteDocumentsUser = Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))]
# 복구 불가(파괴적) 작업 전용 게이트. 현재 정책은 쓰기 권한과 동일하지만,
# 향후 쓰기 권한을 넓히더라도 파괴적 작업 정책은 이 한 줄에서만 조정한다.
DestructiveDocumentsUser = Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))]


def _actor_id(user: AdminUser) -> str:
    return user.username or user.user_id


async def _record_document_audit(
    db: AsyncSession,
    *,
    request: Request,
    actor: AdminUser,
    action: str,
    resource_id: UUID | str | None = None,
    metadata: dict | None = None,
) -> None:
    await audit_log_service.record(
        db,
        actor=actor,
        action=action,
        resource_type="document",
        resource_id=str(resource_id) if resource_id else None,
        request=request,
        metadata=metadata,
    )


def _document_action_audit_metadata(action_result: dict) -> dict:
    return {
        "document_action_id": str(action_result.get("id")),
        "action_type": action_result.get("action_type"),
        "status": action_result.get("status"),
        "job_id": action_result.get("job_id"),
        "reason": action_result.get("reason"),
        "metadata": action_result.get("metadata") or {},
    }


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDocumentsUser,
    q: Annotated[str | None, Query(description="문서명 또는 source_path 검색어")] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    data_source_type: str | None = None,
    filter: Annotated[  # noqa: A002 - query param name, matches the frontend contract
        Literal["rag", "nl2sql", "datamart"] | None,
        Query(
            description=(
                "rag: NL2SQL·데이터마트가 아닌 모든 문서 / nl2sql: NL2SQL 데이터셋만 / "
                "datamart: 데이터마트만. 생략 시 전체"
            )
        ),
    ] = None,
    access_scope: Literal["open", "close"] | None = None,
    is_conversation: bool | None = None,
    conversation_id: UUID | None = None,
    organization_code: Annotated[str | None, Query(description="조직 코드 필터")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    retired_filters = {
        "department",
        "business_name",
        "year",
        "region",
        "document_type",
        "published_date",
        "effective_date",
        "business_domain",
        "version",
    }
    rejected = sorted(retired_filters.intersection(request.query_params))
    if rejected:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported document metadata filters: {', '.join(rejected)}",
        )
    filters = DocumentFilters(
        q=q,
        status=status_filter,
        data_source_type=data_source_type,
        filter=filter,
        access_scope=access_scope,
        is_conversation=is_conversation,
        conversation_id=conversation_id,
        organization_code=organization_code,
        page=page,
        page_size=page_size,
    )
    documents, total = await document_service.list_documents(db, filters, current_user)
    return {"documents": documents, "total": total, "page": page, "page_size": page_size}


@router.get("/stats", response_model=DocumentStatsResponse)
async def document_stats(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDocumentsUser,
) -> dict:
    return await document_service.get_stats(db, current_user)


@router.post("/upload", response_model=IngestJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(description="수집/색인할 원본 문서 파일")],
    current_user: WriteDocumentsUser,
    organization_code: Annotated[str | None, Query(description="문서 조직 코드")] = None,
    organization_code_form: Annotated[str | None, Form(alias="organization_code")] = None,
    source_type: Annotated[str | None, Form(description="관리자가 선택한 문서 출처 유형")] = None,
    access_scope: Annotated[str | None, Form(description="검색 공개 범위: open | close (기본 close)")] = None,
    document_title: Annotated[str | None, Form(description="관리자가 입력한 문서 제목")] = None,
) -> dict:
    result = await document_service.start_upload(
        file,
        organization_code=organization_code_form or organization_code,
        actor=current_user,
        source_type=source_type,
        access_scope=access_scope,
        document_title=document_title,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_upload_requested",
        resource_id=result["job_id"],
        metadata={
            "job_id": result["job_id"],
            "filename": result.get("filename"),
            "content_type": result.get("content_type"),
            "organization_code": result.get("organization_code"),
            "access_scope": access_scope or "close",
        },
    )
    return result


@router.post("/datamart/validate", response_model=DatamartValidateResponse)
async def validate_datamart_table(
    body: DatamartValidateRequest,
    current_user: WriteDocumentsUser,
) -> dict:
    """데이터마트 테이블(또는 뷰)이 있고 조회할 수 있는지 확인하고 컬럼 정보를 돌려준다. 저장하지 않는다."""
    return await document_service.inspect_datamart_table(body.table_name)


@router.post("/datamart", response_model=DatamartRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_datamart_table(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    body: DatamartRegisterRequest,
    current_user: WriteDocumentsUser,
) -> dict:
    """데이터마트 테이블을 문서관리에 데이터마트 문서로 등록한다. 데이터는 복사하지 않는다."""
    result = await document_service.register_datamart_table(
        db,
        table_name=body.table_name,
        document_title=body.document_title,
        access_scope=body.access_scope,
        column_list=body.column_list,
        description=body.description,
        organization_code=body.organization_code,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_datamart_registered",
        resource_id=result["document_id"],
        metadata={
            "table_name": result["table_name"],
            "source_path": result["source_path"],
            "organization_code": result["organization_code"],
            "access_scope": result["access_scope"],
        },
    )
    return result


@router.post("/batch", response_model=IngestJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_document_batch(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    files: Annotated[list[UploadFile], File(description="개발/스모크용 multipart batch 파일 목록")],
    current_user: WriteDocumentsUser,
    organization_code: Annotated[str | None, Query(description="문서 조직 코드")] = None,
    access_scope: Annotated[str | None, Form(description="검색 공개 범위: open | close (기본 close)")] = None,
) -> dict:
    result = await document_service.start_batch_upload(
        files,
        organization_code=organization_code,
        actor=current_user,
        access_scope=access_scope,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_batch_upload_requested",
        resource_id=result["job_id"],
        metadata={
            "job_id": result["job_id"],
            "total_files": result.get("total_files"),
            "organization_code": result.get("organization_code"),
            "access_scope": access_scope or "close",
        },
    )
    return result


@router.post("/batch/manifest", response_model=IngestJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_document_manifest_batch(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    manifest: Annotated[BatchManifestRequest, Body(description="RustFS object_key 기반 batch manifest")],
    current_user: WriteDocumentsUser,
    organization_code: Annotated[str | None, Query(description="문서 조직 코드")] = None,
) -> dict:
    entries = [_manifest_item_to_file_entry(item, source="manifest") for item in manifest.items]
    result = document_service.start_manifest_batch(entries, organization_code=organization_code, actor=current_user)
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_manifest_batch_requested",
        resource_id=result["job_id"],
        metadata={
            "job_id": result["job_id"],
            "total_files": result.get("total_files"),
            "organization_code": result.get("organization_code"),
        },
    )
    return result


@router.get("/jobs/{job_id}")
async def get_document_job_status(
    job_id: Annotated[str, Path(description="조회할 Celery 작업 ID")],
    _: ReadDocumentsUser,
) -> dict:
    return document_service.get_job_status(job_id)


@router.get("/batch/{job_id}")
async def get_document_batch_status(
    job_id: Annotated[str, Path(description="조회할 batch 작업 ID")],
    _: ReadDocumentsUser,
) -> dict:
    return document_service.get_batch_status(job_id)


@router.post("/debug/parse-preview", response_model=IngestJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_document_parse_preview(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File(description="저장 없이 parser preview할 문서")],
    current_user: WriteDocumentsUser,
    organization_code: Annotated[str | None, Query(description="문서 조직 코드")] = None,
) -> dict:
    result = await document_service.start_parse_preview(file, organization_code=organization_code, actor=current_user)
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_parse_preview_requested",
        resource_id=result["job_id"],
        metadata={
            "job_id": result["job_id"],
            "filename": result.get("filename"),
            "content_type": result.get("content_type"),
            "organization_code": result.get("organization_code"),
        },
    )
    return result


@router.get("/debug/parse-preview/{job_id}")
async def get_document_parse_preview(
    job_id: Annotated[str, Path(description="조회할 preview 작업 ID")],
    _: ReadDocumentsUser,
) -> dict:
    return document_service.get_parse_preview(job_id)


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDocumentsUser,
    document_id: UUID,
) -> dict:
    return await document_service.get_document_or_404(db, document_id, current_user)


@router.patch("/{document_id}", response_model=DocumentDetailResponse)
async def update_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    body: DocumentUpdateRequest,
) -> dict:
    result = await document_service.update_document_metadata(
        db,
        document_id,
        updates=body.model_dump(exclude_unset=True),
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_metadata_updated",
        resource_id=document_id,
        metadata={
            "fields": sorted(body.model_dump(exclude_unset=True).keys()),
            "qdrant_sync": result.get("metadata_update_sync"),
        },
    )
    return result


@router.patch(
    "/{document_id}/access-scope",
    response_model=DocumentAccessScopeUpdateResponse,
)
async def update_document_access_scope(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    body: DocumentAccessScopeUpdateRequest,
) -> dict:
    result = await document_service.update_document_access_scope(
        db,
        document_id,
        access_scope=body.access_scope,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_access_scope_updated",
        resource_id=document_id,
        metadata={
            "access_scope": result["access_scope"],
            "qdrant_sync": result["qdrant_sync"],
        },
    )
    return result


@router.get("/{document_id}/versions", response_model=DocumentVersionListResponse)
async def list_document_versions(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDocumentsUser,
    document_id: UUID,
) -> dict:
    versions = await document_service.list_versions(db, document_id, current_user)
    return {"document_id": document_id, "versions": versions}


@router.post("/{document_id}/versions/{version_id}/activate", response_model=DocumentActionResponse)
async def activate_document_version(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    version_id: UUID,
    body: DocumentActionRequest | None = None,
) -> dict:
    body = body or DocumentActionRequest()
    result = await document_service.activate_document_version(
        db,
        document_id,
        version_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_version_activate",
        resource_id=version_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result


@router.delete("/{document_id}/versions/{version_id}", response_model=DocumentActionResponse)
async def delete_document_version(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    version_id: UUID,
    body: DocumentActionRequest | None = None,
) -> dict:
    body = body or DocumentActionRequest()
    result = await document_service.delete_document_version(
        db,
        document_id,
        version_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_version_delete",
        resource_id=version_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result


@router.get("/{document_id}/chunks", response_model=DocumentChunkListResponse)
async def list_document_chunks(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDocumentsUser,
    document_id: UUID,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    chunks, total = await document_service.list_chunks(
        db,
        document_id,
        page=page,
        page_size=page_size,
        actor=current_user,
    )
    return {"chunks": chunks, "total": total, "page": page, "page_size": page_size}


@router.get("/{document_id}/download-url", response_model=DocumentDownloadUrlResponse)
async def get_document_download_url(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDocumentsUser,
    document_id: UUID,
) -> dict:
    result = await document_service.build_download_url(db, document_id, current_user)
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_download_url_issued",
        resource_id=document_id,
        metadata={
            "object_key": result.get("object_key"),
            "expires_in_seconds": result.get("expires_in_seconds"),
            "presigned": result.get("presigned"),
        },
    )
    return result


@router.post("/{document_id}/reindex", response_model=DocumentActionResponse, status_code=status.HTTP_202_ACCEPTED)
async def reindex_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    body: DocumentActionRequest | None = None,
) -> dict:
    body = body or DocumentActionRequest()
    result = await document_service.reindex_document(
        db,
        document_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_reindex_requested",
        resource_id=document_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result


@router.delete("/{document_id}", response_model=DocumentActionResponse, response_model_exclude_none=True)
async def disable_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    body: DocumentActionRequest | None = None,
) -> dict:
    body = body or DocumentActionRequest()
    result = await document_service.disable_document(
        db,
        document_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_logical_delete",
        resource_id=document_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result


@router.post("/{document_id}/reconcile", response_model=DocumentActionResponse, response_model_exclude_none=True)
async def reconcile_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    body: DocumentActionRequest | None = None,
) -> dict:
    body = body or DocumentActionRequest()
    result = await document_service.reconcile_document(
        db,
        document_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_reconcile",
        resource_id=document_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result


@router.post("/{document_id}/restore", response_model=DocumentActionResponse, response_model_exclude_none=True)
async def restore_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDocumentsUser,
    document_id: UUID,
    body: DocumentActionRequest | None = None,
) -> dict:
    body = body or DocumentActionRequest()
    result = await document_service.restore_document(
        db,
        document_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_restore",
        resource_id=document_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result


@router.delete("/{document_id}/physical", response_model=DocumentActionResponse, response_model_exclude_none=True)
async def physical_delete_document(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    document_id: UUID,
    current_user: DestructiveDocumentsUser,
    body: DocumentPhysicalDeleteRequest,
) -> dict:
    result = await document_service.physical_delete_document(
        db,
        document_id,
        requested_by=_actor_id(current_user),
        reason=body.reason,
        actor=current_user,
    )
    await _record_document_audit(
        db,
        request=request,
        actor=current_user,
        action="document_physical_delete",
        resource_id=document_id,
        metadata=_document_action_audit_metadata(result),
    )
    return result
