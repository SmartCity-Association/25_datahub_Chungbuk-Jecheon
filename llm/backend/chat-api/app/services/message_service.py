from __future__ import annotations

from typing import Any

from pydantic import ValidationError
from starlette import status

from app.errors import RichResponseErrorCode, rich_response_error
from app.models import ChatMessage
from app.schemas.message import (
    MessageMetadata,
    MessageResponse,
    RichResponse,
)

_HTML_FORMAT = "html"


def _is_disallowed_html_payload(candidate: dict[str, Any]) -> bool:
    response_format = candidate.get("format")
    return "html" in candidate or (isinstance(response_format, str) and response_format.lower() == _HTML_FORMAT)


def coerce_rich_response(
    payload: Any,
    *,
    strict: bool = True,
) -> dict[str, Any] | None:
    if payload is None:
        return None

    if isinstance(payload, str):
        if strict:
            raise rich_response_error(
                RichResponseErrorCode.RICH_RESPONSE_GENERATION_FAILED,
                "RAG worker returned a string rich response payload",
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="rich_response must be an object with format and content.",
            )
        return None
    elif isinstance(payload, dict):
        candidate = dict(payload)
        if _is_disallowed_html_payload(candidate):
            if strict:
                raise rich_response_error(
                    RichResponseErrorCode.DISALLOWED_RICH_RESPONSE_HTML,
                    "RAG worker returned a disallowed HTML rich response payload",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="format=html and html fields are not allowed in rich response v2.",
                )
            return None
    else:
        if strict:
            raise rich_response_error(
                RichResponseErrorCode.RICH_RESPONSE_GENERATION_FAILED,
                "RAG worker returned an unsupported rich response payload",
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"payload_type={type(payload).__name__}",
            )
        return None

    try:
        return RichResponse.model_validate(candidate).model_dump(mode="json", exclude_none=True)
    except ValidationError as exc:
        if strict:
            raise rich_response_error(
                RichResponseErrorCode.INVALID_RICH_RESPONSE,
                "RAG worker returned an invalid rich response payload",
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=str(exc),
            ) from exc
        return None


def serialize_message(message: ChatMessage) -> MessageResponse:
    metadata = None
    if message.response_metadata is not None:
        metadata = MessageMetadata.model_validate(message.response_metadata)

    rich_response = None
    if message.rich_response is not None:
        rich_response = coerce_rich_response(
            message.rich_response,
            strict=False,
        )

    return MessageResponse(
        id=message.id,
        session_id=message.session_id,
        role=message.role,
        content=message.content,
        rich_response=rich_response,
        sources=message.sources or [],
        follow_up_questions=message.follow_up_questions or [],
        metadata=metadata,
        run_id=message.run_id,
        status=message.status,
        error_code=message.error_code,
        error_stage=message.error_stage,
        created_at=message.created_at,
        files=message.files or None
    )
