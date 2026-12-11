from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.identity import (
    IdentityUserCreate,
    IdentityUserListResponse,
    IdentityUserResponse,
    IdentityUserStatusUpdate,
    OrganizationListResponse,
)
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.identities import identity_service

router = APIRouter()


@router.get("/organizations", response_model=OrganizationListResponse)
async def list_organizations(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))],
):
    """조직/지역 목록 조회"""
    organizations = await identity_service.list_organizations(db)
    return {"organizations": organizations}


@router.get("/users", response_model=IdentityUserListResponse)
async def list_identity_users(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))],
    q: Annotated[str | None, Query(description="username/email/display_name 검색어")] = None,
    organization_code: Annotated[str | None, Query(description="조직 코드 필터")] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """사전 등록 사용자 목록 조회"""
    users, total = await identity_service.list_users(
        db,
        q=q,
        organization_code=organization_code,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return {"users": users, "total": total}


@router.post("/users", response_model=IdentityUserResponse, status_code=status.HTTP_201_CREATED)
async def pre_register_identity_user(
    body: IdentityUserCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))],
):
    """OIDC external subject 기반 사용자 사전 등록/갱신"""
    return await identity_service.pre_register_user(db, body.model_dump())


@router.patch("/users/{user_id}/status", response_model=IdentityUserResponse)
async def update_identity_user_status(
    user_id: UUID,
    body: IdentityUserStatusUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))],
):
    """사전 등록 사용자 활성/비활성 상태 변경"""
    return await identity_service.update_user_status(db, user_id, body.status)
