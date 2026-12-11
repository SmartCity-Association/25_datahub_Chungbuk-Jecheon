from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    document_title: str
    # Nullable so GET/PATCH /documents/{id} doesn't 500 for an older row
    # missing these, or one where the RustFS upload legitimately never ran.
    source_path: str | None = None
    source_type: str
    checksum: str | None = None
    parser: str | None = None
    access_scope: str | None = None
    is_conversation: bool = False
    conversation_id: UUID | None = None
    data_source_type: str | None = None
    object_key: str | None = None
    tenant_id: str | None = None
    organization_code: str | None = None
    data_source_id: str | None = None
    parser_metadata: dict | None = None
    chunk_count: int = 0
    status: str
    indexed_at: datetime | None = None
    updated_at: datetime | None = None
    # NL2SQL-only in practice (ingest-generated column/type listing +
    # user edits) but not resource-restricted at the schema level — a RAG
    # document can carry a description too now that PATCH accepts one.
    column_list: str | None = None
    description: str | None = None


class DocumentListItem(BaseModel):
    """Trimmed row shape for GET /documents — just what the file list screen renders.

    Covers both RAG documents and NL2SQL datasets (same ingest.documents
    table): fields only one of the two ever populates (source_path, checksum,
    table_name, column_list, ...) are deliberately left out rather than sent
    as null noise. Use DocumentDetailResponse for the single-item view.
    """

    model_config = ConfigDict(from_attributes=True)

    document_id: UUID
    document_title: str
    source_type: str
    data_source_type: str | None = None
    access_scope: str | None = None
    chunk_count: int = 0
    status: str
    indexed_at: datetime | None = None
    updated_at: datetime | None = None


class DocumentListResponse(BaseModel):
    documents: list[DocumentListItem]
    total: int
    page: int
    page_size: int


class DocumentDetailResponse(DocumentSummary):
    pass


class DocumentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_title: str | None = Field(default=None, min_length=1, max_length=500)
    data_source_type: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    # Overwrites the stored column_list outright (see
    # DocumentRepository.update_document_metadata). Column-by-column notes for a
    # wide dataset run past 2000 chars, so this is higher than description's cap.
    # Keep it >= ingest-worker's MAX_COLUMN_LIST_LENGTH, and in step with the admin
    # UI's COLUMN_LIST_MAX_LENGTH, or untouched datasets 422 on save.
    column_list: str | None = Field(default=None, max_length=5000)


class DocumentAccessScopeUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_scope: Literal["open", "close"]


class DocumentAccessScopeUpdateResponse(BaseModel):
    document_id: UUID
    access_scope: str
    is_conversation: bool
    conversation_id: UUID | None = None
    qdrant_sync: dict


class DatamartValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_name: str = Field(min_length=1, max_length=64, description="데이터마트의 테이블 또는 뷰 이름")


class DatamartColumnResponse(BaseModel):
    name: str
    data_type: str
    column_type: str
    nullable: bool
    comment: str = ""


class DatamartValidateResponse(BaseModel):
    database: str
    table_name: str
    columns: list[DatamartColumnResponse]
    # 컬럼 설명 입력란의 초기값. 관리자가 고쳐서 등록 요청에 그대로 보낸다.
    column_list: str


class DatamartRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table_name: str = Field(min_length=1, max_length=64)
    document_title: str | None = Field(default=None, max_length=500, description="비우면 테이블 이름")
    access_scope: Literal["open", "close"] | None = Field(default=None, description="기본 close")
    # 비우면 서버가 데이터마트 컬럼 정보로 만든다. 상한은 DocumentUpdateRequest.column_list와 같다.
    column_list: str | None = Field(default=None, max_length=5000)
    description: str | None = Field(default=None, max_length=2000)
    organization_code: str | None = Field(default=None, max_length=80)


class DatamartRegisterResponse(BaseModel):
    document_id: UUID
    document_title: str
    data_source_type: str
    table_name: str
    source_path: str
    access_scope: str
    organization_code: str | None = None
    status: str
    column_list: str
    description: str | None = None


class DocumentVersionResponse(BaseModel):
    version_id: UUID
    document_title: str
    source_path: str | None = None
    source_type: str | None = None
    checksum: str | None = None
    object_key: str | None = None
    tenant_id: str | None = None
    organization_code: str | None = None
    data_source_id: str | None = None
    chunk_count: int = 0
    status: str
    is_active: bool
    indexed_at: datetime | None = None
    updated_at: datetime | None = None
    parser_metadata: dict | None = None


class DocumentVersionListResponse(BaseModel):
    document_id: UUID
    versions: list[DocumentVersionResponse]


class DocumentChunkResponse(BaseModel):
    chunk_id: UUID
    document_id: UUID
    chunk_index: int
    content: str
    section_title: str | None = None
    page_numbers: list[int] | None = None
    is_table: bool = False
    keywords: list[str] | None = None
    access_scope: str | None = None
    is_conversation: bool = False
    conversation_id: UUID | None = None
    created_at: datetime | None = None


class DocumentChunkListResponse(BaseModel):
    chunks: list[DocumentChunkResponse]
    total: int
    page: int
    page_size: int


class DocumentDownloadUrlResponse(BaseModel):
    document_id: UUID
    object_key: str
    download_url: str
    expires_in_seconds: int
    presigned: bool = Field(
        default=True,
        description="True이면 RustFS/S3 호환 presigned GET URL입니다.",
    )


class DocumentStatsResponse(BaseModel):
    total_documents: int
    total_chunks: int
    indexed_documents: int
    failed_documents: int
    last_updated_at: datetime | None = None
    by_status: list[dict]
    by_data_source_type: list[dict]


class IngestJobResponse(BaseModel):
    job_id: str
    status: str
    filename: str | None = None
    content_type: str | None = None
    total_files: int | None = None
    source: str | None = None
    organization_code: str | None = None


class DocumentActionRequest(BaseModel):
    requested_by: str | None = None
    reason: str | None = None


class DocumentPhysicalDeleteRequest(BaseModel):
    """복구 불가능한 영구 삭제 요청. 감사 추적을 위해 사유를 필수로 받는다."""

    requested_by: str | None = None
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("reason must not be blank")
        return stripped


class DocumentActionResponse(BaseModel):
    id: UUID
    document_id: UUID
    action_type: str
    status: str
    requested_by: str | None = None
    job_id: str | None = None
    reason: str | None = None
    metadata: dict = Field(default_factory=dict)
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentReconcileRequest(DocumentActionRequest):
    pass
