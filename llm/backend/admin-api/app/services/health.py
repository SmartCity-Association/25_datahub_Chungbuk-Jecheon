from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import boto3
import httpx
from qdrant_client import QdrantClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import Settings, settings

ComponentCheck = Callable[[], Awaitable[dict[str, Any]]]


async def build_health_summary(
    *,
    engine: AsyncEngine,
    redis_client: Any,
    app_settings: Settings | None = None,
) -> dict[str, Any]:
    app_settings = app_settings or settings
    checks = [
        _check_component("admin-api", "api", "self", _check_self),
        _check_component("postgres", "database", app_settings.postgres_db, lambda: _check_postgres(engine)),
        _check_component(
            "redis",
            "cache",
            f"{app_settings.redis_host}:{app_settings.redis_port}",
            lambda: _check_redis(redis_client),
        ),
        _check_component(
            "qdrant",
            "vector_db",
            f"{app_settings.qdrant_host}:{app_settings.qdrant_port}/{app_settings.qdrant_collection}",
            lambda: _check_qdrant(app_settings),
        ),
        _check_component(
            "object-storage",
            "object_storage",
            app_settings.object_storage_bucket,
            lambda: _check_object_storage(app_settings),
        ),
        _check_component("chat-api", "api", app_settings.chat_service_url, lambda: _check_chat_api(app_settings)),
    ]
    components = await asyncio.gather(*checks)

    critical = {"admin-api", "postgres", "redis"}
    critical_down = any(c["name"] in critical and c["status"] == "down" for c in components)
    any_down = any(c["status"] == "down" for c in components)
    if critical_down:
        overall = "down"
    elif any_down:
        overall = "degraded"
    else:
        overall = "healthy"

    return {
        "status": overall,
        "service": app_settings.app_name,
        "tenant_id": app_settings.tenant_id,
        "tenant_name": app_settings.tenant_name,
        "components": components,
    }


async def _check_component(
    name: str,
    component_type: str,
    target: str,
    check: ComponentCheck,
    *,
    timeout_seconds: float = 2.0,
) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        details = await asyncio.wait_for(check(), timeout=timeout_seconds)
        status = details.pop("status", "healthy")
        error = None
    except TimeoutError:
        status = "down"
        details = {}
        error = f"timeout after {timeout_seconds:.1f}s"
    except Exception as exc:  # noqa: BLE001 - health summary must not fail the whole endpoint.
        status = "down"
        details = {}
        error = str(exc)

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    result: dict[str, Any] = {
        "name": name,
        "type": component_type,
        "status": status,
        "target": target,
        "latency_ms": elapsed_ms,
    }
    if error:
        result["error"] = error
    if details:
        result["details"] = details
    return result


async def _check_self() -> dict[str, Any]:
    return {"status": "healthy"}


async def _check_postgres(engine: AsyncEngine) -> dict[str, Any]:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return {"status": "healthy"}


async def _check_redis(redis_client: Any) -> dict[str, Any]:
    await redis_client.ping()
    return {"status": "healthy"}


async def _check_qdrant(app_settings: Settings) -> dict[str, Any]:
    def _get_collection() -> dict[str, Any]:
        client = QdrantClient(host=app_settings.qdrant_host, port=app_settings.qdrant_port, timeout=2)
        info = client.get_collection(app_settings.qdrant_collection)
        points_count = getattr(info, "points_count", None)
        vectors_count = getattr(info, "vectors_count", None)
        return {
            "status": "healthy",
            "collection": app_settings.qdrant_collection,
            "points_count": points_count,
            "vectors_count": vectors_count,
        }

    return await asyncio.to_thread(_get_collection)


async def _check_object_storage(app_settings: Settings) -> dict[str, Any]:
    def _head_bucket() -> dict[str, Any]:
        client = boto3.client(
            "s3",
            endpoint_url=app_settings.object_storage_url,
            aws_access_key_id=app_settings.object_storage_key,
            aws_secret_access_key=app_settings.object_storage_secret,
            region_name=app_settings.object_storage_region,
        )
        client.head_bucket(Bucket=app_settings.object_storage_bucket)
        return {
            "status": "healthy",
            "bucket": app_settings.object_storage_bucket,
            "prefix": app_settings.object_storage_prefix,
        }

    return await asyncio.to_thread(_head_bucket)


async def _check_chat_api(app_settings: Settings) -> dict[str, Any]:
    url = f"{app_settings.chat_service_url.rstrip('/')}/health"
    async with httpx.AsyncClient(timeout=2.0) as client:
        response = await client.get(url)
    if response.status_code >= 400:
        return {"status": "down", "http_status": response.status_code}
    return {"status": "healthy", "http_status": response.status_code}
