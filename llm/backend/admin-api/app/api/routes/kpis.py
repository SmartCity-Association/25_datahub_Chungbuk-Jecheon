from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.kpi import (
    KpiCompletedEventMetricsResponse,
    KpiEventCreate,
    KpiEventResponse,
    KpiOverviewResponse,
    KpiPublicDataMetricsResponse,
    KpiUserMetricsResponse,
)
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.kpis import kpi_service

router = APIRouter()
ReadKpiUser = Annotated[
    AdminUser,
    Depends(require_admin_roles("viewer", "member", "admin", "owner", "super_admin")),
]
WriteKpiUser = Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))]


@router.get("/overview", response_model=KpiOverviewResponse)
async def kpi_overview(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_overview(db, current_user)


@router.get("/users", response_model=KpiUserMetricsResponse)
async def kpi_users(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_user_metrics(db, current_user)


@router.get("/settlement-info", response_model=KpiCompletedEventMetricsResponse)
async def kpi_settlement_info(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_settlement_info_metrics(db, current_user)


@router.get("/settlement-recommendations", response_model=KpiCompletedEventMetricsResponse, deprecated=True)
async def kpi_settlement_recommendations(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_settlement_info_metrics(db, current_user)


@router.get("/tourism", response_model=KpiCompletedEventMetricsResponse)
async def kpi_tourism(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_tourism_metrics(db, current_user)


@router.get("/public-data-integrations", response_model=KpiPublicDataMetricsResponse)
async def kpi_public_data_integrations(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_public_data_metrics(db, current_user)


@router.get("/data-integrations", response_model=KpiPublicDataMetricsResponse)
async def kpi_data_integrations(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
) -> dict:
    return await kpi_service.get_public_data_metrics(db, current_user)


@router.get("/export")
async def export_kpis(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadKpiUser,
    format: Annotated[Literal["csv"], Query(description="Export format. CSV만 지원한다.")] = "csv",  # noqa: A002
) -> Response:
    csv_body = await kpi_service.export_csv(db, current_user)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kpi_export.csv"'},
    )


@router.post("/events", response_model=KpiEventResponse, status_code=201)
async def create_kpi_event(
    body: KpiEventCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteKpiUser,
) -> dict:
    return await kpi_service.create_event(db, body.model_dump(), current_user)
