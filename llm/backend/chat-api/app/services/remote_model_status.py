"""Per-worker readiness cache for a GPU host; HTTP runs only in the monitor task."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import suppress
from datetime import UTC, datetime

import httpx

from app.config import settings
from app.services.model_status import ChatReadinessResponse, ModelReadiness, _coerce_llm_status, _parse_time

LOG = logging.getLogger(__name__)
AGENT_TAG = "smartcity.deploy.agent"


def response(llm: ModelReadiness) -> ChatReadinessResponse:
    messages = {
        "ready": "chat service is ready",
        "deploying": "chat model is deploying",
        "unavailable": "chat model is unavailable",
        "unknown": "chat service model status is unknown",
    }
    return ChatReadinessResponse(status=llm.status, message=messages[llm.status], models={"llm": llm})


class RemoteModelStatusMonitor:
    def __init__(self, config=settings, client=None):
        self.config = config
        self.client = client
        self.task = None
        self.last_refresh = float("-inf")
        self.cached = response(ModelReadiness(status="unknown"))
        self.management_available = None
        self.multi_host = False

    def readiness(self):
        if time.monotonic() - self.last_refresh > self.config.model_status_cache_ttl:
            return response(ModelReadiness(status="unknown", last_error="GPU readiness probe is not fresh"))
        return self.cached.model_copy(deep=True)

    async def start(self):
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=self.config.model_status_request_timeout)
        self.task = asyncio.create_task(self.run(), name="gpu-model-readiness")

    async def close(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        if self.client:
            await self.client.aclose()

    def host_state(self, value):
        """서버 하나의 하트비트 태그를 상태로 바꾼다. 오래됐거나 이 모델의 것이 아니면 None."""
        try:
            heartbeat = json.loads(value)
            seen = _parse_time(heartbeat.get("seen_at"))
            if (
                seen is None
                or not -5 <= (datetime.now(UTC) - seen).total_seconds() <= self.config.model_status_heartbeat_ttl
            ):
                return None
            raw = heartbeat.get("llm")
            if not isinstance(raw, dict) or raw.get("name") != self.config.model_status_model_name:
                return None
            llm = _coerce_llm_status(raw)
        except (ValueError, TypeError, AttributeError):
            return None
        return llm if llm.status != "unknown" else None

    def snapshot(self, result):
        result.raise_for_status()
        tags = result.json()["registered_model"].get("tags", [])
        tags = tags if isinstance(tags, dict) else {tag["key"]: tag["value"] for tag in tags}
        # GPU 서버가 여러 대이면 에이전트가 서버별 태그(AGENT_TAG.<ID>)를 쓴다. 서버 1대는 AGENT_TAG 하나.
        heartbeats = {key: value for key, value in tags.items() if key == AGENT_TAG or key.startswith(AGENT_TAG + ".")}
        self.multi_host = any(key != AGENT_TAG for key in heartbeats)
        states = [state for state in map(self.host_state, heartbeats.values()) if state is not None]
        if not states:
            return None
        # 한 대라도 ready면 ready. 모두 ready가 아닐 때만 배포 중/사용 불가로 본다.
        for status in ("ready", "deploying"):
            for state in states:
                if state.status == status:
                    return state
        return states[0]

    async def refresh(self):
        config = self.config
        headers = {}
        auth = None
        if config.model_status_mlflow_token:
            headers["Authorization"] = f"Bearer {config.model_status_mlflow_token}"
        elif config.model_status_mlflow_username:
            auth = (config.model_status_mlflow_username, config.model_status_mlflow_password)
        health_headers = {}
        if config.model_status_llm_api_key:
            health_headers["Authorization"] = f"Bearer {config.model_status_llm_api_key}"
        registry, health = await asyncio.gather(
            self.client.get(
                config.model_status_mlflow_uri.rstrip("/") + "/api/2.0/mlflow/registered-models/get",
                params={"name": config.model_status_model_name},
                headers=headers,
                auth=auth,
            ),
            self.client.get(config.model_status_llm_health_url, headers=health_headers),
            return_exceptions=True,
        )
        llm = None
        try:
            if not isinstance(registry, Exception):
                llm = self.snapshot(registry)
        except (ValueError, KeyError, TypeError, AttributeError, httpx.HTTPError):
            pass
        management_available = llm is not None
        if management_available != self.management_available:
            LOG.log(
                logging.INFO if management_available else logging.WARNING,
                "model_management_connection",
                extra={"available": management_available},
            )
            self.management_available = management_available
        healthy = not isinstance(health, Exception) and health.status_code == 200
        busy = llm is not None and llm.status in {"deploying", "unavailable"}
        if busy and self.multi_host and healthy:
            # 서버가 여러 대일 때는 한쪽이 배포 중이어도 로드밸런서 뒤의 다른 서버가 응답하면 서비스 가능하다.
            llm = ModelReadiness(status="ready", name=config.model_status_model_name)
        elif busy:
            pass
        elif not healthy:
            llm = ModelReadiness(status="unavailable", last_error="GPU health check failed")
        elif llm is None:
            # The engine is healthy, but its registry version cannot be verified.
            llm = ModelReadiness(status="ready", name=config.model_status_model_name)
        self.cached = response(llm)
        self.last_refresh = time.monotonic()

    async def run(self):
        while True:
            try:
                await self.refresh()
            except Exception:
                # An unexpected monitor failure must expire the cache rather than
                # leave an indefinitely ready response behind.
                LOG.exception("remote_model_status_refresh_failed")
            await asyncio.sleep(self.config.model_status_poll_interval)


_monitor = None


def get_monitor():
    global _monitor
    if _monitor is None:
        _monitor = RemoteModelStatusMonitor()
    return _monitor
