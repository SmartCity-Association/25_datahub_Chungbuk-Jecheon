from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from common.errors import register_exception_handlers
from common.logging import setup_logging
from common.middleware import add_common_middleware
from fastapi import FastAPI
from sqlalchemy import text

from app.api.routes import documents
from app.config import settings
from app.database import close_connections, engine
from app.metrics_middleware import PrometheusMetricsMiddleware
from app.telemetry import telemetry

# Configure structured logging once at module import (per gunicorn worker).
setup_logging(debug=settings.debug)

# Plan 007 D-11 / R1: surface auth_enabled=False loudly so a misconfigured
# production instance is obvious in the logs (the value is also reported by
# /health for runtime introspection).
if not settings.auth_enabled:
    from common.logging import get_logger as _get_logger

    _get_logger(__name__).warning(
        "auth_disabled_at_startup",
        note="All requests will be served as the sentinel dev-user. "
             "Do NOT enable AUTH_ENABLED=false in production.",
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
    monitor = None
    if settings.model_status_source == "mlflow":
        from app.services.remote_model_status import get_monitor

        monitor = get_monitor()
        await monitor.start()
    try:
        yield
    finally:
        if monitor:
            await monitor.close()
        telemetry.flush()
        await close_connections()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.debug or settings.swagger_ui_enabled else None,
    redoc_url="/redoc" if settings.debug else None,
    root_path=settings.root_path,
)

# CORS + AccessLog + RequestId, in correct order. Replaces the previous
# direct CORSMiddleware registration and the bespoke `catch_exceptions`
# middleware which leaked str(exc) on 5xx (security issue).
add_common_middleware(app, allowed_origins=["*"])
# Outermost ASGI wrapper: request latency + status (skips `/metrics`).
app.add_middleware(PrometheusMetricsMiddleware)

# Standardised handlers for AppError / RequestValidationError / Exception.
register_exception_handlers(app)


# ── Health (Plan 007 D-9: intentionally NOT behind get_current_user) ──
@app.get("/health", tags=["system"])
async def health():
    return {
        "status": "ok",
        "service": settings.app_name,
        # Plan 007 D-11 / R1: expose auth_enabled so monitoring can alert
        # if it ever flips to False outside of explicit dev environments.
        "auth_enabled": settings.auth_enabled,
    }


@app.get("/health/ready", tags=["system"])
async def readiness():
    """DB, Redis 연결까지 확인하는 readiness probe"""
    from app.database import redis_client

    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    await redis_client.ping()
    return {"status": "ready", "service": settings.app_name}


async def metrics():  # pragma: no cover - thin wrapper
    """Prometheus exposition format (``chat_api_*`` time series)."""
    from fastapi import Response

    from app.metrics import render_metrics

    content, media_type = render_metrics()

    return Response(
        content=content,
        media_type=media_type,
    )


app.add_api_route("/metrics", metrics, methods=["GET"], tags=["system"])
_rp = (settings.root_path or "").strip().rstrip("/")
if _rp:
    app.add_api_route(
        f"{_rp}/metrics",
        metrics,
        methods=["GET"],
        tags=["system"],
        include_in_schema=False,
    )


# ── Routes ───────────────────────────────────────────────
from app.api.routes import (  # noqa: E402
    auth as auth_routes,
)
from app.api.routes import (  # noqa: E402
    conversation_files,
    conversations,
    export,
    feedback,
    messages,
    rag,
    system,
)
from app.api.routes import readiness as chat_readiness  # noqa: E402

# /auth and /health are reachable without a token; everything else requires
# Authorization: Bearer <jwt> via Depends(get_current_user) on the routes.
app.include_router(auth_routes.router, prefix="/auth", tags=["auth"])
app.include_router(system.router, prefix="/health", tags=["system"])
app.include_router(conversations.router, prefix="/conversations", tags=["conversations"])
app.include_router(conversation_files.router, prefix="/conversations", tags=["conversation-files"])
app.include_router(messages.router, prefix="/messages", tags=["messages"])
app.include_router(feedback.router, prefix="/feedback", tags=["feedback"])
app.include_router(export.router, prefix="/export", tags=["export"])
app.include_router(rag.router, prefix="/rag", tags=["rag"])
app.include_router(documents.router, prefix="/documents", tags=["documents"])
app.include_router(chat_readiness.router, prefix="/health", tags=["system"])
