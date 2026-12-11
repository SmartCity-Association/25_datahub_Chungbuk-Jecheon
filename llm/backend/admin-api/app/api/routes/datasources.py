from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.repositories.datasources import DatasourceFilters
from app.schemas.datasource import DatasourceCreate, DatasourceListResponse, DatasourceResponse, DatasourceRunResponse
from app.security.admin_auth import AdminUser, require_admin_roles
from app.services.datasources import datasource_service
from app.services.documents import document_service

router = APIRouter()
ReadDatasourcesUser = Annotated[
    AdminUser,
    Depends(require_admin_roles("viewer", "member", "admin", "owner", "super_admin")),
]
WriteDatasourcesUser = Annotated[AdminUser, Depends(require_admin_roles("admin", "owner", "super_admin"))]


@router.get("", response_model=DatasourceListResponse)
async def list_datasources(
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: ReadDatasourcesUser,
    q: Annotated[str | None, Query(description="이름 또는 source_key 검색어")] = None,
    type_filter: Annotated[str | None, Query(alias="type")] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    organization_code: Annotated[str | None, Query(description="조직 코드 필터")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """데이터소스 현황 조회"""
    filters = DatasourceFilters(
        q=q,
        source_type=type_filter,
        status=status_filter,
        organization_code=organization_code,
        page=page,
        page_size=page_size,
    )
    datasources, total = await datasource_service.list_datasources(db, filters, current_user)
    return {"datasources": datasources, "total": total}


@router.post("", response_model=DatasourceResponse, status_code=status.HTTP_201_CREATED)
async def create_datasource(
    body: DatasourceCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDatasourcesUser,
):
    """공공데이터/API/행정자료 연계 카탈로그 등록"""
    return await datasource_service.create_datasource(db, body.model_dump(), current_user)


@router.post("/sync")
async def sync_datasource():
    """데이터소스 동기화 트리거"""
    return {"message": "sync started"}


@router.post("/{datasource_id}/sync", response_model=DatasourceRunResponse, status_code=status.HTTP_202_ACCEPTED)
async def sync_datasource_by_id(
    datasource_id: UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: WriteDatasourcesUser,
):
    """특정 데이터소스 동기화 run 생성"""
    return await datasource_service.start_sync(db, datasource_id, current_user)


@router.get("/stats")
async def datasource_stats(
    db: Annotated[AsyncSession, Depends(get_db)],
    _: ReadDatasourcesUser,
):
    """지식베이스 통계 (문서 수, 청크 수, 최종 업데이트 등)"""
    stats = await document_service.get_stats(db)
    return {
        "total_documents": stats["total_documents"],
        "total_chunks": stats["total_chunks"],
        "total_datasources": len(stats["by_data_source_type"]),
        "last_updated": stats["last_updated_at"],
        "by_data_source_type": stats["by_data_source_type"],
    }
