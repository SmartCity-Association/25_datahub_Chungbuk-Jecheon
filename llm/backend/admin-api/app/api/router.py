from fastapi import APIRouter

from app.api.routes import (
    audit_logs,
    auth,
    datasource_ingest,
    datasources,
    documents,
    feedback_report,
    identity,
    kpis,
    observability,
    token_usage,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(audit_logs.router, prefix="/audit-logs", tags=["audit-logs"])
api_router.include_router(datasources.router, prefix="/datasources", tags=["datasources"])
api_router.include_router(
    datasource_ingest.router,
    prefix="/datasources/ingest",
    tags=["datasource-ingest"],
    deprecated=True,
)
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(
    feedback_report.router,
    prefix="/feedback-report",
    tags=["feedback-report"],
)
api_router.include_router(identity.router, prefix="/identity", tags=["identity"])
api_router.include_router(kpis.router, prefix="/kpis", tags=["kpis"])
api_router.include_router(observability.router, prefix="/observability", tags=["observability"])
api_router.include_router(token_usage.router, prefix="/token-usage", tags=["token-usage"])
