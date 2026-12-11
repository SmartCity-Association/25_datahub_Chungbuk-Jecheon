from __future__ import annotations

import csv
from io import StringIO

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.repositories.kpis import KpiRepository, KpiScope
from app.security.admin_auth import AdminUser

SETTLEMENT_INFO_EVENT_TYPES = (
    "settlement_info_answer_completed",
    "settlement_recommendation_explanation_completed",
)
TOURISM_EVENT_TYPES = (
    "tourism_answer_completed",
    "tourism_recommendation_completed",
)
KPI_EXPORT_COLUMNS = (
    "kpi_code",
    "kpi_name",
    "value",
    "target_year1",
    "achievement_rate_percent",
    "source",
    "last_event_at",
    "note",
)


class KpiService:
    def __init__(self, repository: KpiRepository | None = None) -> None:
        self.repository = repository or KpiRepository()

    async def get_user_metrics(self, db: AsyncSession, actor: AdminUser | None = None) -> dict:
        metrics = await self.repository.get_user_metrics(db, self._scope_for_actor(actor))
        return {
            "unique_users": int(metrics.get("unique_users") or 0),
            "total_sessions": int(metrics.get("total_sessions") or 0),
            "last_session_at": metrics.get("last_session_at"),
            "source": "chat_sessions.user_id",
            "note": "비로그인 단말 기준 고유 사용자 수는 현재 Prometheus/로그 보강 집계가 필요합니다.",
        }

    async def get_settlement_info_metrics(self, db: AsyncSession, actor: AdminUser | None = None) -> dict:
        metrics = await self.repository.get_completed_event_metrics(
            db,
            SETTLEMENT_INFO_EVENT_TYPES,
            self._scope_for_actor(actor),
        )
        return {
            "completed_count": int(metrics.get("completed_count") or 0),
            "last_completed_at": metrics.get("last_completed_at"),
            "source": "admin.kpi_events",
            "note": (
                "SFR-003 추천/분석 모델 실행이 아니라 "
                "LLM의 정주 정보 답변 또는 외부 추천 결과 설명 완료 건수입니다."
            ),
        }

    async def get_tourism_metrics(self, db: AsyncSession, actor: AdminUser | None = None) -> dict:
        metrics = await self.repository.get_completed_event_metrics(
            db,
            TOURISM_EVENT_TYPES,
            self._scope_for_actor(actor),
        )
        return {
            "completed_count": int(metrics.get("completed_count") or 0),
            "last_completed_at": metrics.get("last_completed_at"),
            "source": "admin.kpi_events",
            "note": "SFR-013 관광정보 답변 또는 관광 추천 설명 완료 이벤트 기준입니다.",
        }

    async def get_public_data_metrics(self, db: AsyncSession, actor: AdminUser | None = None) -> dict:
        metrics = await self.repository.get_public_data_metrics(db, self._scope_for_actor(actor))
        return {
            "integrated_source_types": int(metrics.get("integrated_source_types") or 0),
            "integrated_documents": int(metrics.get("integrated_documents") or 0),
            "last_integrated_at": metrics.get("last_integrated_at"),
            "source": "admin.data_sources",
            "note": "status=active이고 공공데이터/행정자료 유형인 데이터소스 카탈로그 기준입니다.",
        }

    async def get_overview(self, db: AsyncSession, actor: AdminUser | None = None) -> dict:
        users = await self.get_user_metrics(db, actor)
        settlement_info = await self.get_settlement_info_metrics(db, actor)
        tourism = await self.get_tourism_metrics(db, actor)
        public_data = await self.get_public_data_metrics(db, actor)
        conversation_answers = await self.repository.get_conversation_answer_metrics(
            db, settings.tenant_id, self._scope_for_actor(actor)
        )
        return {
            "metrics": [
                {
                    "code": "cumulative_users",
                    "name": "누적/고유 사용자 수",
                    "value": users["unique_users"],
                    "target_year1": 100,
                    "source": users["source"],
                    "note": users["note"],
                    "last_event_at": users["last_session_at"],
                },
                {
                    "code": "settlement_info_answer_completed",
                    "name": "정착지 정보 답변/추천 결과 설명 완료 건수",
                    "value": settlement_info["completed_count"],
                    "target_year1": 50,
                    "source": settlement_info["source"],
                    "note": settlement_info["note"],
                    "last_event_at": settlement_info["last_completed_at"],
                },
                {
                    "code": "tourism_answer_completed",
                    "name": "관광정보 답변/추천 설명 완료 건수",
                    "value": tourism["completed_count"],
                    "target_year1": None,
                    "source": tourism["source"],
                    "note": tourism["note"],
                    "last_event_at": tourism["last_completed_at"],
                },
                {
                    "code": "public_data_integrations",
                    "name": "공공데이터 신규 연계 건수",
                    "value": public_data["integrated_source_types"],
                    "target_year1": 5,
                    "source": public_data["source"],
                    "note": public_data["note"],
                    "last_event_at": public_data["last_integrated_at"],
                },
                {
                    "code": "llm_conversation_answer_completed",
                    "name": "LLM 대화형 질의응답 처리건수",
                    "value": conversation_answers["completed_count"],
                    "source": "chat_messages.request_message_id",
                    "note": (
                        "일반 대화에서 정상 답변이 저장된 질문당 1건으로 집계합니다. "
                        "자연어 SQL은 조회에 성공해 결과가 있는 경우만 포함합니다."
                    ),
                    "last_event_at": conversation_answers["last_completed_at"],
                },
            ]
        }

    async def export_csv(self, db: AsyncSession, actor: AdminUser | None = None) -> str:
        overview = await self.get_overview(db, actor)
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=KPI_EXPORT_COLUMNS)
        writer.writeheader()
        for metric in overview["metrics"]:
            writer.writerow(self._export_row(metric))
        return "\ufeff" + output.getvalue()

    def _export_row(self, metric: dict) -> dict:
        value = int(metric.get("value") or 0)
        target_year1 = metric.get("target_year1")
        achievement_rate = None
        if target_year1:
            achievement_rate = round((value / int(target_year1)) * 100, 2)
        return {
            "kpi_code": metric.get("code") or "",
            "kpi_name": metric.get("name") or "",
            "value": value,
            "target_year1": target_year1 or "",
            "achievement_rate_percent": achievement_rate if achievement_rate is not None else "",
            "source": metric.get("source") or "",
            "last_event_at": metric.get("last_event_at") or "",
            "note": metric.get("note") or "",
        }

    async def create_event(self, db: AsyncSession, data: dict, actor: AdminUser | None = None) -> dict:
        data = self._with_actor_organization(data, actor)
        try:
            return await self.repository.create_event(db, data)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    def _scope_for_actor(self, actor: AdminUser | None) -> KpiScope:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return KpiScope()
        return KpiScope(allowed_organization_codes=actor.organization_codes)

    def _with_actor_organization(self, data: dict, actor: AdminUser | None) -> dict:
        if actor is None or actor.is_superadmin or "super_admin" in actor.roles:
            return data
        metadata = dict(data.get("metadata") or {})
        organization_code = data.get("organization_code") or metadata.get("organization_code")
        if organization_code:
            if organization_code not in actor.organization_codes:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization scope is not allowed")
        elif len(actor.organization_codes) == 1:
            organization_code = actor.organization_codes[0]
        else:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="organization_code is required")
        metadata["organization_code"] = organization_code
        return {**data, "metadata": metadata}


kpi_service = KpiService()
