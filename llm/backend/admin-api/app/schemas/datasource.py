from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DatasourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    type: str = Field(..., description="public_api | public_file | administrative_data | document | local")
    source_key: str = Field(..., min_length=1, max_length=300)
    organization_code: str | None = Field(default=None, max_length=80)
    status: str = "active"
    owner_department: str | None = None
    description: str | None = None
    metadata: dict = Field(default_factory=dict)
    integrated_at: datetime | None = None


class DatasourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    type: str  # local | network | api
    source_key: str
    organization_code: str | None = None
    document_count: int
    status: str  # active | inactive | syncing
    owner_department: str | None = None
    description: str | None = None
    metadata: dict = Field(default_factory=dict)
    integrated_at: datetime | None = None
    last_sync_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DatasourceListResponse(BaseModel):
    datasources: list[DatasourceResponse]
    total: int


class KnowledgeBaseStats(BaseModel):
    total_documents: int
    total_chunks: int
    total_datasources: int
    last_updated: datetime | None = None
    storage_size_mb: float = 0


class DatasourceRunResponse(BaseModel):
    id: UUID
    data_source_id: UUID
    job_id: str | None = None
    status: str
    total_items: int
    success_items: int
    failed_items: int
    metadata: dict = Field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
