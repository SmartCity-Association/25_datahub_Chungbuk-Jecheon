from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class KpiMetric(BaseModel):
    code: str
    name: str
    value: int
    target_year1: int | None = None
    source: str
    note: str | None = None
    last_event_at: datetime | None = None


class KpiOverviewResponse(BaseModel):
    metrics: list[KpiMetric]


class KpiUserMetricsResponse(BaseModel):
    unique_users: int
    total_sessions: int
    source: str
    last_session_at: datetime | None = None
    note: str | None = None


class KpiCompletedEventMetricsResponse(BaseModel):
    completed_count: int
    source: str
    last_completed_at: datetime | None = None
    note: str | None = None


class KpiPublicDataMetricsResponse(BaseModel):
    integrated_source_types: int
    integrated_documents: int
    source: str
    last_integrated_at: datetime | None = None
    note: str | None = None


class KpiEventCreate(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=80)
    event_key: str | None = Field(default=None, max_length=200)
    user_id: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=200)
    organization_code: str | None = Field(default=None, max_length=80)
    subject_type: str | None = Field(default=None, max_length=80)
    subject_id: str | None = Field(default=None, max_length=120)
    metadata: dict = Field(default_factory=dict)
    occurred_at: datetime | None = None


class KpiEventResponse(BaseModel):
    id: UUID
    event_type: str
    event_key: str | None = None
    user_id: str | None = None
    department: str | None = None
    subject_type: str | None = None
    subject_id: str | None = None
    metadata: dict = Field(default_factory=dict)
    occurred_at: datetime
    created_at: datetime
