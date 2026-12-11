from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

OrgRole = Literal["owner", "admin", "member"]
UserStatus = Literal["active", "disabled", "invited"]


class OrganizationResponse(BaseModel):
    id: UUID
    code: str
    name: str
    organization_type: str
    status: str
    metadata: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class OrganizationListResponse(BaseModel):
    organizations: list[OrganizationResponse]


class IdentityMembershipCreate(BaseModel):
    organization_code: str = Field(min_length=1, max_length=80)
    role: OrgRole


class IdentityMembershipResponse(BaseModel):
    organization_id: UUID
    organization_code: str
    organization_name: str
    role: OrgRole
    status: str


class IdentityUserCreate(BaseModel):
    external_idp: str = Field(min_length=1, max_length=120)
    external_subject: str = Field(min_length=1, max_length=200)
    username: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)
    user_type: str = Field(min_length=1, max_length=80)
    status: UserStatus = "active"
    is_superadmin: bool = False
    metadata: dict = Field(default_factory=dict)
    memberships: list[IdentityMembershipCreate] = Field(default_factory=list)


class IdentityUserStatusUpdate(BaseModel):
    status: UserStatus


class IdentityUserResponse(BaseModel):
    id: UUID
    external_idp: str
    external_subject: str
    username: str | None = None
    email: str | None = None
    display_name: str | None = None
    user_type: str
    status: str
    is_superadmin: bool
    metadata: dict = Field(default_factory=dict)
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    memberships: list[IdentityMembershipResponse] = Field(default_factory=list)


class IdentityUserListResponse(BaseModel):
    users: list[IdentityUserResponse]
    total: int
