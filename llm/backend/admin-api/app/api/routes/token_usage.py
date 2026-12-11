from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.token_usage import TokenUsageResponse
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.token_usage import token_usage_service

router = APIRouter()


@router.get("", response_model=TokenUsageResponse)
async def get_token_usage(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[AdminUser, Depends(require_admin_roles("viewer", "member", "admin", "owner", "super_admin"))],
) -> dict:
    return await token_usage_service.get_usage(db)
