from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from common.privacy import PrivateRequest
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Rating(StrEnum):
    LIKE = "like"
    DISLIKE = "dislike"


class DislikeReason(StrEnum):
    INCORRECT_OR_INCOMPLETE = "incorrect_or_incomplete"
    IRRELEVANT_SOURCES = "irrelevant_sources"
    MISSING_INFORMATION = "missing_information"
    STYLE_OR_TONE = "style_or_tone"
    OTHER = "other"


class FeedbackCreate(PrivateRequest):
    message_id: UUID
    rating: Rating
    comment: str | None = Field(None, max_length=2000)
    dislike_reasons: list[DislikeReason] | None = None
    langfuse_trace_id: str | None = Field(
        None,
        max_length=128,
        description="Optional Langfuse trace id to attach feedback score",
    )

    @model_validator(mode="after")
    def validate_dislike_reasons(self) -> FeedbackCreate:
        if self.rating == Rating.LIKE:
            if self.dislike_reasons is not None:
                raise ValueError("dislike_reasons must be null when rating is like")
            return self

        if not self.dislike_reasons:
            raise ValueError("at least one dislike reason is required when rating is dislike")

        selected = set(self.dislike_reasons)
        self.dislike_reasons = [reason for reason in DislikeReason if reason in selected]
        if self.dislike_reasons == [DislikeReason.OTHER] and not (self.comment or "").strip():
            raise ValueError("comment is required when other is the only dislike reason")
        return self


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    message_id: UUID
    user_id: UUID | None = None
    rating: Rating
    comment: str | None = None
    dislike_reasons: list[DislikeReason] | None = None
    created_at: datetime


class FeedbackListResponse(BaseModel):
    conversation_id: UUID
    feedbacks: list[FeedbackResponse]
    total: int
    page: int
    size: int
    has_next: bool
