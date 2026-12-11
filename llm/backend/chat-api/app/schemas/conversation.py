from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from common.privacy import PrivateRequest
from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(PrivateRequest):
    title: str | None = Field(None, max_length=500)
    session_type: Literal["CONVERSATION", "DOCUMENT"] = "CONVERSATION"


class ConversationUpdate(PrivateRequest):
    title: str = Field(..., max_length=500)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    admin_id: str | None = None
    title: str | None = None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime
    session_type: Literal["CONVERSATION", "DOCUMENT"] = "CONVERSATION"


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]
    total: int
    page: int
    size: int
    has_next: bool
