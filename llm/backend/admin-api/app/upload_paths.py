"""Upload path helpers for admin ingest endpoints."""

from __future__ import annotations

from pathlib import Path, PurePath
from uuid import uuid4

_MAX_EXTENSION_BYTES = 32


def build_temp_upload_path(upload_dir: str, original_filename: str | None) -> str:
    """Build a short filesystem-safe temp path while preserving the file extension."""
    return str(Path(upload_dir) / f"{uuid4().hex}{_safe_suffix(original_filename)}")


def _safe_suffix(original_filename: str | None) -> str:
    suffix = PurePath(original_filename or "").suffix.lower()
    if not suffix or "/" in suffix or "\\" in suffix:
        return ".bin"
    if len(suffix.encode("utf-8")) > _MAX_EXTENSION_BYTES:
        return ".bin"
    return suffix
