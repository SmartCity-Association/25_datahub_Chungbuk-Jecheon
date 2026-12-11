"""표준화된 에러 응답과 예외 핸들러.

main.py에서 사용하는 예시:
    from common.errors import register_exception_handlers
    register_exception_handlers(app)
"""

from __future__ import annotations

from enum import StrEnum

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from common.logging import get_logger
from common.privacy import redact_pii

logger = get_logger(__name__)


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
    status_code: int
    error_code: str | None = None
    error_name: str | None = None

    def contract_dump(self) -> dict:
        data = self.model_dump()
        if data.get("error_code") is None:
            data.pop("error_code", None)
        if data.get("error_name") is None:
            data.pop("error_name", None)
        return data


class ServiceErrorCode(StrEnum):
    """서비스별 에러 코드 enum이 상속받는 기본 클래스."""


class AppError(Exception):
    """HTTP 상태 코드를 함께 담는 기본 애플리케이션 예외."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail: str | None = None,
        error_code: str | None = None,
        error_name: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail
        self.error_code = error_code
        self.error_name = error_name

    def to_response(self) -> ErrorResponse:
        return ErrorResponse(
            error=self.message,
            detail=self.detail,
            status_code=self.status_code,
            error_code=self.error_code,
            error_name=self.error_name,
        )


class NotFoundError(AppError):
    def __init__(self, resource: str, resource_id: str) -> None:
        super().__init__(
            f"{resource} not found: {resource_id}",
            status_code=status.HTTP_404_NOT_FOUND,
        )


class ConflictError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=status.HTTP_409_CONFLICT)


class AuthenticationError(AppError):
    """요청에 유효한 인증 정보가 없을 때 쓰는 예외다. (401)

    Plan 007 D-4에서는 FastAPI 기본 ``HTTPException``이 만드는
    ``{"detail": "..."}`` 형식 대신, 다른 API와 같은 ``ErrorResponse``
    envelope로 401 응답을 통일한다.
    """

    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, status_code=status.HTTP_401_UNAUTHORIZED)


class AuthorizationError(AppError):
    """인증된 사용자가 리소스 권한이 없을 때 쓰는 예외다. (403)

    현재 Plan 007에서는 소유권 위반을 의도적으로 404로 반환하므로
    직접 쓰이지 않는다. (D-3, 정보 누설 방지) 이후 403과 404를
    구분해야 하는 라우트(예: 관리자 도구)를 위해 남겨둔 예외다.
    """

    def __init__(self, message: str = "Forbidden") -> None:
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN)


class ExternalServiceError(AppError):
    def __init__(self, service: str, detail: str | None = None) -> None:
        super().__init__(
            f"External service error: {service}",
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail,
        )


class StreamGoneError(AppError):
    """Plan 009 D-7: SSE stream key가 만료되어 사라진 경우다.

    resume 라우트 ``GET /messages/{cid}/stream/{sid}`` 에서 요청한
    ``stream:{sid}`` key가 Redis에 더 이상 없을 때 반환한다.
    클라이언트는 같은 stream id를 계속 재시도하기보다 새 요청을
    시작하는 쪽으로 fallback해야 한다.
    """

    def __init__(self, stream_id: str) -> None:
        super().__init__(
            f"Stream {stream_id} no longer available",
            status_code=status.HTTP_410_GONE,
        )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_req: Request, exc: AppError) -> JSONResponse:
        logger.warning("app_error", error=exc.message, status_code=exc.status_code)
        return JSONResponse(
            status_code=exc.status_code,
            content=redact_pii(exc.to_response().contract_dump()),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_req: Request, exc: RequestValidationError) -> JSONResponse:
        logger.warning("validation_error", errors=str(exc.errors()))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=ErrorResponse(
                error="Validation error",
                detail=redact_pii(str(exc.errors())),
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            ).contract_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_req: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled_error", error=str(exc))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error="Internal server error",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ).contract_dump(),
        )
