from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOG_DIR = PROJECT_ROOT / "log"
DEFAULT_LEVEL = logging.INFO


def _build_formatter(label: str) -> logging.Formatter:
    return logging.Formatter(
        f"[%(asctime)s][{label}|%(funcName)s:%(lineno)s] >> %(message)s"
    )


def _has_file_handler(logger: logging.Logger, file_path: Path) -> bool:
    target = str(file_path.resolve())
    for handler in logger.handlers:
        if isinstance(handler, logging.FileHandler):
            try:
                if Path(handler.baseFilename).resolve() == Path(target):
                    return True
            except OSError:
                continue
    return False


def _has_stream_handler(logger: logging.Logger) -> bool:
    return any(
        isinstance(handler, logging.StreamHandler)
        and not isinstance(handler, logging.FileHandler)
        for handler in logger.handlers
    )


def get_logger(
    name: str,
    *,
    level: int = DEFAULT_LEVEL,
    log_dir: Path | None = None,
    use_file: bool = True,
    use_stream: bool = True,
) -> logging.Logger:
    logger_name = f"cb.{name}"
    logger = logging.getLogger(logger_name)
    logger.setLevel(level)
    logger.propagate = False

    formatter = _build_formatter(name)
    resolved_log_dir = Path(log_dir or DEFAULT_LOG_DIR)
    resolved_log_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y%m%d")
    log_file_path = resolved_log_dir / f"{name}_{today}.log"

    if use_file and not _has_file_handler(logger, log_file_path):
        file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    if use_stream and not _has_stream_handler(logger):
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)
        logger.addHandler(stream_handler)

    return logger


class CustomLogger:
    """Backward-compatible wrapper around project logging configuration."""

    def __init__(
        self,
        filename: str,
        *,
        level: int = DEFAULT_LEVEL,
        log_dir: Path | None = None,
    ) -> None:
        self.today = datetime.now().strftime("%Y%m%d")
        self.logFileName = f"{filename}_{self.today}.log"
        self.logFormat = _build_formatter(filename)
        self.logDir = Path(log_dir or DEFAULT_LOG_DIR)

        self.logger = get_logger(
            filename,
            level=level,
            log_dir=self.logDir,
            use_file=True,
            use_stream=True,
        )
        self.fileLogger = self.logger
        self.streamLogger = self.logger

    def file_info(self, msg: str) -> None:
        self.fileLogger.info(msg, stacklevel=2)

    def stream_info(self, msg: str) -> None:
        self.streamLogger.info(msg, stacklevel=2)

    def file_error(self, msg: str) -> None:
        self.fileLogger.error(msg, stacklevel=2)

    def stream_error(self, msg: str) -> None:
        self.streamLogger.error(msg, stacklevel=2)

