from __future__ import annotations

from common.errors import AppError, ServiceErrorCode
from fastapi import status


class RichResponseErrorCode(ServiceErrorCode):
    INVALID_RICH_RESPONSE = "CHAT-RICH-001"
    DISALLOWED_RICH_RESPONSE_HTML = "CHAT-RICH-002"
    RICH_RESPONSE_GENERATION_FAILED = "CHAT-RICH-003"
    RICH_RESPONSE_PERSISTENCE_FAILED = "CHAT-RICH-004"


class RichResponseError(AppError):
    """Rich response 검증 및 전달 실패에 쓰는 기본 예외."""

    def __init__(
        self,
        code: RichResponseErrorCode,
        message: str,
        *,
        status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail: str | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            detail=detail,
            error_code=code.value,
            error_name=code.name,
        )


def rich_response_error(
    code: RichResponseErrorCode,
    message: str,
    *,
    status_code: int = status.HTTP_422_UNPROCESSABLE_CONTENT,
    detail: str | None = None,
) -> RichResponseError:
    """chat-api rich response 예외를 간단히 만드는 팩토리 함수."""

    return RichResponseError(code, message, status_code=status_code, detail=detail)
