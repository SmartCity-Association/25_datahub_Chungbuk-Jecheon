from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from common.errors import register_exception_handlers
from common.logging import setup_logging
from common.middleware import add_common_middleware
from fastapi import FastAPI
from sqlalchemy import text

from app.config import settings
from app.database import close_connections, engine, redis_client
from app.security.csrf import add_csrf_middleware
from app.services.health import build_health_summary

setup_logging(debug=settings.debug)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    async with engine.begin() as conn:
        await conn.execute(text("SELECT 1"))
    yield
    await close_connections()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc" if settings.debug else None,
    root_path=settings.root_path,
)

add_common_middleware(app, allowed_origins=["*"])
add_csrf_middleware(app)
register_exception_handlers(app)


# ── Health ───────────────────────────────────────────────
@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok", "service": settings.app_name}


@app.get("/health/ready", tags=["system"])
async def readiness():
    """DB, Redis 연결까지 확인하는 readiness probe"""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    await redis_client.ping()
    return {"status": "ready", "service": settings.app_name}


@app.get("/health/summary", tags=["system"])
async def health_summary():
    """Admin dashboard용 주요 의존성 상태 요약."""
    return await build_health_summary(engine=engine, redis_client=redis_client)


# ── Routes ───────────────────────────────────────────────
from app.api.router import api_router  # noqa: E402

app.include_router(api_router)
