"""Shared Pydantic schemas used across services."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TimestampMixin(BaseModel):
    created_at: datetime
    updated_at: datetime | None = None


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


class PagedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total: int
    page: int
    size: int
    pages: int
    items: list


class HealthResponse(BaseModel):
    status: str
    service: str


class SourceInfo(BaseModel):
    """Source citation attached to RAG answers."""

    document_id: UUID
    document_title: str
    page_number: int | None = None
    chunk_content: str
    highlighted_content: str | None = None
    similarity_score: float
    source_url: str | None = None
