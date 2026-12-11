from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.schemas.observability import ExternalLinkListResponse
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.observability import observability_link_service

router = APIRouter()


@router.get("/links", response_model=ExternalLinkListResponse)
async def list_observability_links(
    _: Annotated[AdminUser, Depends(require_admin_roles("viewer", "admin", "super_admin"))],
) -> dict:
    return observability_link_service.list_links()
