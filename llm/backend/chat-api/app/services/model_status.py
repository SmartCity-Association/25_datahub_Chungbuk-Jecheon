from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from common.errors import AppError
from fastapi import status
from pydantic import BaseModel, Field

from app.config import settings

MODEL_KIND_LLM = "llm"
READY_STATUS = "ready"
VALID_MODEL_STATUSES = {"ready", "deploying", "unavailable"}


class ModelReadiness(BaseModel):
    status: Literal["ready", "deploying", "unavailable", "unknown"]
    name: str | None = None
    version: str | None = None
    alias: str | None = None
    artifact_path: str | None = None
    deploy_started_at: str | None = None
    deploy_timeout_seconds: int | None = None
    last_error: str | None = None
    updated_at: str | None = None


class ChatReadinessResponse(BaseModel):
    status: Literal["ready", "deploying", "unavailable", "unknown"]
    message: str
    models: dict[str, ModelReadiness] = Field(default_factory=dict)


class ChatModelUnavailableError(AppError):
    def __init__(self, readiness: ChatReadinessResponse) -> None:
        super().__init__(
            "Chat model is not ready",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=readiness.message,
            error_code="CHAT_MODEL_NOT_READY",
            error_name=readiness.status,
        )
        self.readiness = readiness


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _read_status_file(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    if not isinstance(data, dict):
        raise ValueError("model status root must be an object")
    return data


def _coerce_llm_status(raw: Any) -> ModelReadiness:
    if not isinstance(raw, dict):
        return ModelReadiness(status="unknown", last_error="llm model status is missing")

    model_status = raw.get("status")
    if model_status not in VALID_MODEL_STATUSES:
        model_status = "unknown"

    deploy_timeout = raw.get("deploy_timeout_seconds")
    try:
        deploy_timeout_seconds = int(deploy_timeout) if deploy_timeout is not None else None
    except (TypeError, ValueError):
        deploy_timeout_seconds = None

    deploy_started_at = raw.get("deploy_started_at")
    last_error = raw.get("last_error")
    if model_status == "deploying" and deploy_timeout_seconds:
        started = _parse_time(deploy_started_at)
        if started is not None:
            elapsed = (datetime.now(UTC) - started).total_seconds()
            if elapsed > deploy_timeout_seconds:
                model_status = "unavailable"
                last_error = last_error or "deploy timeout exceeded"

    return ModelReadiness(
        status=model_status,
        name=raw.get("name"),
        version=str(raw["version"]) if raw.get("version") is not None else None,
        alias=raw.get("alias"),
        artifact_path=raw.get("artifact_path"),
        deploy_started_at=deploy_started_at,
        deploy_timeout_seconds=deploy_timeout_seconds,
        last_error=last_error,
        updated_at=raw.get("updated_at"),
    )


def get_chat_readiness(path: str | None = None) -> ChatReadinessResponse:
    if path is None and settings.model_status_source == "mlflow":
        from app.services.remote_model_status import get_monitor

        return get_monitor().readiness()
    status_file = Path(path or settings.model_status_path).expanduser()
    try:
        data = _read_status_file(status_file)
    except Exception as exc:
        llm = ModelReadiness(status="unknown", last_error=str(exc))
        return ChatReadinessResponse(
            status="unknown",
            message="chat service model status is unknown",
            models={MODEL_KIND_LLM: llm},
        )

    if data is None:
        llm = ModelReadiness(status="unknown", last_error="model status file not found")
        return ChatReadinessResponse(
            status="unknown",
            message="chat service model status is unknown",
            models={MODEL_KIND_LLM: llm},
        )

    models = data.get("models")
    llm = _coerce_llm_status(models.get(MODEL_KIND_LLM) if isinstance(models, dict) else None)
    message_by_status = {
        "ready": "chat service is ready",
        "deploying": "chat model is deploying",
        "unavailable": "chat model is unavailable",
        "unknown": "chat service model status is unknown",
    }
    return ChatReadinessResponse(
        status=llm.status,
        message=message_by_status[llm.status],
        models={MODEL_KIND_LLM: llm},
    )


def ensure_chat_model_ready() -> ChatReadinessResponse:
    readiness = get_chat_readiness()
    if readiness.status != READY_STATUS:
        raise ChatModelUnavailableError(readiness)
    return readiness
