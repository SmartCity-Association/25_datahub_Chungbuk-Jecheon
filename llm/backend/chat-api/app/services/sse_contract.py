"""SSE wire-contract helpers for chat message streaming."""

from __future__ import annotations

import json
from typing import Any

from app.errors import RichResponseErrorCode
from app.services.message_service import coerce_rich_response


def parse_sse_payload(chunk: str) -> tuple[str | None, dict | None]:
    entry_id = None
    payload = None
    for line in chunk.splitlines():
        if line.startswith("id: "):
            entry_id = line[4:]
        elif line.startswith("data: "):
            try:
                maybe_payload = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if isinstance(maybe_payload, dict):
                payload = maybe_payload
    return entry_id, payload


def format_sse_frame(entry_id: str | None, event_type: str, data: Any) -> str:
    payload = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
    lines = []
    if entry_id is not None:
        lines.append(f"id: {entry_id}")
    if event_type in {"done", "error"}:
        lines.append(f"event: {event_type}")
    lines.append(f"data: {payload}")
    return "\n".join(lines) + "\n\n"


def normalize_rich_response_event(
    event_data: Any,
) -> dict | None:
    return coerce_rich_response(
        event_data,
        strict=False,
    )


def build_retryable_rich_response_error() -> dict[str, Any]:
    return {
        "error_code": RichResponseErrorCode.INVALID_RICH_RESPONSE.value,
        "message": "리치 응답 렌더링에 실패했습니다. 다시 시도해 주세요.",
        "retryable": True,
    }


def build_synthetic_rich_response(
    *,
    token_parts: list[str],
    error_payload: object | None,
) -> dict | None:
    del token_parts, error_payload
    return None
