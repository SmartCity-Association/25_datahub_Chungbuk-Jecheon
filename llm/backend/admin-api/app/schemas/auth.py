from __future__ import annotations

from pydantic import BaseModel, Field


class LogoutResponse(BaseModel):
    logout_url: str | None = None


class AdminMeResponse(BaseModel):
    user_id: str
    username: str | None = None
    roles: list[str]
    role: str
    external_idp: str | None = None
    external_subject: str | None = None
    user_type: str | None = None
    organization_codes: list[str] = Field(default_factory=list)
    is_superadmin: bool = False


class AdminChatTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    admin_id: str
    is_admin: bool = True
