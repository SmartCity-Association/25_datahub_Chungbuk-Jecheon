from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings, settings


@dataclass(frozen=True)
class LinkDefinition:
    key: str
    label: str
    category: str
    setting_name: str


LINK_DEFINITIONS = (
    LinkDefinition("langfuse_prompts", "프롬프트 등록/관리", "langfuse", "langfuse_prompts_url"),
    LinkDefinition("langfuse_traces", "질의/답변추적", "langfuse", "langfuse_traces_url"),
    LinkDefinition("grafana_service", "서비스 모니터링", "grafana", "grafana_service_dashboard_url"),
    LinkDefinition("grafana_infra", "시스템 모니터링", "grafana", "grafana_infra_dashboard_url"),
    LinkDefinition("langfuse_datasets", "LLM 답변 품질 데이터셋", "langfuse", "langfuse_datasets_url"),
    LinkDefinition("langfuse_evaluations", "LLM 평가", "langfuse", "langfuse_evaluations_url"),
    LinkDefinition("grafana_llm", "LLM 서버 관측", "grafana", "grafana_llm_dashboard_url"),
    LinkDefinition("grafana_user_kpi", "사용자 KPI 관측", "grafana", "grafana_user_kpi_dashboard_url"),
    LinkDefinition("mlflow_models", "모델관리", "mlflow", "mlflow_models_url"),
)


class ObservabilityLinkService:
    def __init__(self, app_settings: Settings | None = None) -> None:
        self.settings = app_settings or settings

    def list_links(self) -> dict:
        links = []
        for definition in LINK_DEFINITIONS:
            url = getattr(self.settings, definition.setting_name, "").strip()
            if not url:
                continue
            links.append(
                {
                    "key": definition.key,
                    "label": definition.label,
                    "category": definition.category,
                    "url": url,
                    "open_in": "new_tab",
                }
            )
        return {"links": links}


observability_link_service = ObservabilityLinkService()
