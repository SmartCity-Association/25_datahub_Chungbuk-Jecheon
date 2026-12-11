from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.schemas.feedback_report import (
    DislikeReason,
    FeedbackEntriesResponse,
    FeedbackSummaryResponse,
)
from app.schemas.llm_quality_report import (
    LlmQualityEntriesResponse,
    LlmQualitySummaryResponse,
    LlmQualityType,
)
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.feedback_report import feedback_report_service
from app.services.llm_quality_report import llm_quality_report_service

router = APIRouter()
ReadFeedbackReportUser = Annotated[
    AdminUser,
    Depends(require_admin_roles("viewer", "member", "admin", "owner", "super_admin")),
]
ReadLlmQualityEntriesUser = Annotated[
    AdminUser,
    Depends(require_admin_roles("member", "admin", "owner", "super_admin")),
]


def _invalid_month(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


def _quality_organization_scope(current_user: AdminUser, organization_code: str | None) -> tuple[str, ...] | None:
    def normalize(code: str) -> str:
        return {"chungbuk": "chungbuk-do", "jecheon": "jecheon-si"}.get(code, code)

    if current_user.is_superadmin:
        return (normalize(organization_code),) if organization_code else None
    allowed = current_user.organization_codes
    if organization_code:
        if organization_code not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization access denied")
        return (normalize(organization_code),)
    return tuple(normalize(code) for code in allowed)


@router.get("/llm-quality/summary", response_model=LlmQualitySummaryResponse)
async def llm_quality_summary(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadFeedbackReportUser,
    month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")],
    organization_code: Annotated[str | None, Query(max_length=80)] = None,
) -> dict:
    try:
        return await llm_quality_report_service.get_summary(
            db,
            tenant_id=settings.tenant_id,
            month=month,
            allowed_organization_codes=_quality_organization_scope(current_user, organization_code),
        )
    except ValueError as exc:
        raise _invalid_month(exc) from exc


@router.get("/llm-quality/entries", response_model=LlmQualityEntriesResponse)
async def llm_quality_entries(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadLlmQualityEntriesUser,
    month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")],
    type: LlmQualityType,
    organization_code: Annotated[str | None, Query(max_length=80)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=20)] = 4,
) -> dict:
    try:
        return await llm_quality_report_service.get_entries(
            db,
            tenant_id=settings.tenant_id,
            month=month,
            quality_type=type,
            page=page,
            size=size,
            allowed_organization_codes=_quality_organization_scope(current_user, organization_code),
        )
    except ValueError as exc:
        raise _invalid_month(exc) from exc


@router.get("/summary", response_model=FeedbackSummaryResponse)
async def feedback_summary(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadFeedbackReportUser,
    month: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None,
) -> dict:
    _ = current_user
    try:
        return await feedback_report_service.get_summary(db, tenant_id=settings.tenant_id, month=month)
    except ValueError as exc:
        raise _invalid_month(exc) from exc


@router.get("/entries", response_model=FeedbackEntriesResponse)
async def feedback_entries(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadFeedbackReportUser,
    month: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None,
    reason: DislikeReason | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    _ = current_user
    try:
        return await feedback_report_service.get_entries(
            db,
            tenant_id=settings.tenant_id,
            month=month,
            reason=reason,
            page=page,
            size=size,
        )
    except ValueError as exc:
        raise _invalid_month(exc) from exc


@router.get("/export")
async def export_feedback_report(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadFeedbackReportUser,
    month: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None,
    reason: DislikeReason | None = None,
) -> Response:
    _ = current_user
    try:
        csv_body, filename = await feedback_report_service.export_csv(
            db,
            tenant_id=settings.tenant_id,
            month=month,
            reason=reason,
        )
    except ValueError as exc:
        raise _invalid_month(exc) from exc
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
