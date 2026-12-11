from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.parsers.base_parser import BaseParser, ParsedDocument
from app.parsers.html_table_normalizer import normalize_html_tables_to_markdown

logger = logging.getLogger(__name__)

_DEFAULT_EXTENSIONS = {".pdf"}


class KordocParser(BaseParser):
    """Kordoc Node package를 제한 시간 있는 subprocess로 실행하는 wrapper."""

    def __init__(
        self,
        *,
        node_binary: str | None = None,
        script_path: str | None = None,
        timeout_sec: int | None = None,
        supported_extensions: set[str] | None = None,
    ) -> None:
        self.supported_extensions = supported_extensions or _configured_extensions()
        self._node_binary = node_binary or settings.kordoc_node_binary
        self._script_path = Path(script_path or settings.kordoc_script_path or _default_script_path())
        self._timeout_sec = timeout_sec or settings.kordoc_timeout_sec

    async def parse(
        self,
        file_path: Path,
        artifacts_dir: Path | None = None,  # noqa: ARG002
    ) -> ParsedDocument:
        if not file_path.exists():
            raise FileNotFoundError(file_path)
        if file_path.suffix.lower() not in self.supported_extensions:
            raise ValueError(f"Kordoc unsupported extension: {file_path.suffix.lower()}")
        if not self._script_path.exists():
            raise FileNotFoundError(f"Kordoc runner script not found: {self._script_path}")

        started_at = time.perf_counter()
        payload = await asyncio.to_thread(self._run_kordoc, file_path)
        duration_ms = int(round((time.perf_counter() - started_at) * 1000))

        if not payload.get("success"):
            raise RuntimeError(
                "Kordoc parse failed: "
                f"code={payload.get('code') or 'unknown'} error={payload.get('error') or 'unknown'}"
            )

        metadata = _build_metadata(
            file_path=file_path,
            payload=payload,
            duration_ms=duration_ms,
            supported_extensions=self.supported_extensions,
        )
        logger.info(
            "kordoc_parse_completed document_filename=%s format=%s block_count=%s duration_ms=%s",
            file_path.name,
            metadata["format"],
            metadata["kordoc_block_count"],
            duration_ms,
        )
        content = normalize_html_tables_to_markdown(str(payload.get("markdown") or "")).strip()

        return ParsedDocument(
            source_path=str(file_path),
            content=content,
            metadata=metadata,
            blocks=(
                payload["blocks"]
                if file_path.suffix.lower() == ".pdf"
                and isinstance(payload.get("blocks"), list)
                and all(isinstance(block, dict) for block in payload["blocks"])
                else []
            ),
        )

    def _run_kordoc(self, file_path: Path) -> dict[str, Any]:
        completed = subprocess.run(
            [self._node_binary, str(self._script_path), str(file_path)],
            capture_output=True,
            text=True,
            timeout=self._timeout_sec,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"Kordoc subprocess failed: returncode={completed.returncode} stderr={_truncate(completed.stderr)}"
            )
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "Kordoc subprocess returned invalid JSON: "
                f"stdout={_truncate(completed.stdout)} stderr={_truncate(completed.stderr)}"
            ) from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Kordoc subprocess returned non-object JSON")
        return payload


def _configured_extensions() -> set[str]:
    values = {item.strip().lower() for item in settings.kordoc_formats.split(",") if item.strip()}
    extensions = {value if value.startswith(".") else f".{value}" for value in values}
    return extensions or _DEFAULT_EXTENSIONS


def _default_script_path() -> str:
    return str(Path(__file__).resolve().parents[2] / "kordoc_runner" / "kordoc_parse.mjs")


def _build_metadata(
    *,
    file_path: Path,
    payload: dict[str, Any],
    duration_ms: int,
    supported_extensions: set[str],
) -> dict[str, Any]:
    warnings = payload.get("warnings") if isinstance(payload.get("warnings"), list) else []
    blocks = payload.get("blocks") if isinstance(payload.get("blocks"), list) else []
    outline = payload.get("outline") if isinstance(payload.get("outline"), list) else []
    document_metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    images = payload.get("images") if isinstance(payload.get("images"), list) else []
    file_type = payload.get("fileType") if isinstance(payload.get("fileType"), str) else file_path.suffix.lstrip(".")

    return {
        "parser": "kordoc",
        "format": file_type,
        "selected_path": "kordoc_subprocess",
        "source_ext": file_path.suffix.lower(),
        "kordoc_block_count": len(blocks),
        "kordoc_warning_count": len(warnings),
        "kordoc_outline_count": len(outline),
        "kordoc_image_count": len(images),
        "kordoc_is_image_based": payload.get("isImageBased"),
        "kordoc_metadata": document_metadata,
        "kordoc_warnings": warnings[:20],
        "kordoc_duration_ms": duration_ms,
        "kordoc_supported_extensions": sorted(supported_extensions),
    }


def _truncate(value: str | None, limit: int = 1000) -> str:
    if not value:
        return ""
    value = value.strip()
    if len(value) <= limit:
        return value
    return f"{value[:limit]}...<truncated>"
