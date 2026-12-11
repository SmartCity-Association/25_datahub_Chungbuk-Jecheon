from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class DislikeReason(StrEnum):
    INCORRECT_OR_INCOMPLETE = "incorrect_or_incomplete"
    IRRELEVANT_SOURCES = "irrelevant_sources"
    MISSING_INFORMATION = "missing_information"
    STYLE_OR_TONE = "style_or_tone"
    OTHER = "other"


class FeedbackReasonBreakdown(BaseModel):
    reason: DislikeReason
    label: str
    count: int
    percent: float


class FeedbackSummaryResponse(BaseModel):
    month: str
    total_feedbacks: int
    total_dislikes: int
    total_likes: int
    dislike_ratio: float
    previous_month_dislikes: int
    previous_month_delta: float | None = None
    previous_month_comparable: bool
    breakdown: list[FeedbackReasonBreakdown]


class FeedbackEntry(BaseModel):
    id: UUID
    message_id: UUID
    session_id: UUID
    user_id: UUID | None = None
    rating: str
    dislike_reasons: list[DislikeReason]
    comment: str | None = None
    prompt_versions: dict[str, int | str] = Field(default_factory=dict)
    created_at: datetime


class FeedbackEntriesResponse(BaseModel):
    items: list[FeedbackEntry]
    total: int
    page: int = Field(ge=1)
    size: int = Field(ge=1, le=100)
    has_next: bool
