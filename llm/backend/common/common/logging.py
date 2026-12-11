"""Structured JSON logging via structlog.

Usage in any service:
    from common.logging import get_logger, setup_logging
    setup_logging(debug=settings.debug)
    logger = get_logger(__name__)
    logger.info("request_processed", user_id=uid, latency_ms=42)
"""

from __future__ import annotations

import json
import logging
import sys

import structlog

from common.privacy import redact_pii


def _redact_log_event(logger, method_name, event_dict):
    """Run after exception rendering and stdlib ExtraAdder (Celery kwargs)."""
    return redact_pii(event_dict)


def _prefixed_json_renderer(
    logger: logging.Logger, method_name: str, event_dict: structlog.types.EventDict
) -> str:
    """Render timestamp/level/callsite as a text prefix, and the rest as JSON."""
    ts = event_dict.pop("timestamp", "")
    level = event_dict.pop("level", "").upper()
    filename = event_dict.pop("filename", "?")
    lineno = event_dict.pop("lineno", "?")
    event_dict.pop("func_name", None)

    json_str = json.dumps(redact_pii(event_dict), ensure_ascii=False)
    return f"{ts} [{level:7}] {filename}:{lineno} - {json_str}"


def setup_logging(*, debug: bool = False, json_output: bool = True) -> None:
    """Configure structlog + stdlib root once at service startup."""
    log_level = logging.DEBUG if debug else logging.INFO

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=False),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        structlog.processors.CallsiteParameterAdder(
            {
                structlog.processors.CallsiteParameter.FILENAME,
                structlog.processors.CallsiteParameter.LINENO,
            }
        ),
    ]

    if json_output and not debug:
        renderer: structlog.types.Processor = _prefixed_json_renderer
    else:
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        # 이 서비스들은 structlog 전용 호출(logger.info("event", key=val) 같은 방식) 대신
        # 거의 다 plain stdlib 로거(logging.getLogger(__name__), celery의
        # get_task_logger())를 쓴다. 그런데 이런 stdlib 로그는 위쪽 structlog.configure()의
        # processors 리스트를 아예 거치지 않고, 오직 이 formatter만 거친다.
        # foreign_pre_chain이 바로 이런 "외부(stdlib) 발생" 로그에 shared_processors를
        # 적용해주는 옵션이다 — 이게 없으면 로그마다 timestamp/level/logger 필드가 통째로
        # 빠지고(실측 확인함), extra={...}로 넘긴 값도 조용히 사라진다(ExtraAdder도 같은
        # 이유로 shared_processors뿐 아니라 여기에도 넣어줘야 함).
        foreign_pre_chain=[*shared_processors, structlog.stdlib.ExtraAdder()],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.format_exc_info,
            _redact_log_event,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(log_level)

    for noisy in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)
