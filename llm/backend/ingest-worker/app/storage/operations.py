"""High-level object storage operations for document files."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from app.config import settings
from app.storage.client import ensure_bucket, get_s3_client

MAX_OBJECT_KEY_PART_BYTES = 80
MAX_OBJECT_FILENAME_BYTES = 180


def build_object_key(
    *,
    document_id: str,
    filename: str,
    conversation_id: str | None = None,
) -> str:
    """Build a browsable source-object key for the original document."""
    document_part = _safe_object_key_part(document_id, default="unknown-document")
    filename_part = _safe_original_filename(filename)
    if conversation_id:
        conversation_part = _safe_object_key_part(conversation_id, default="unknown-conversation")
        key = f"user/{conversation_part}/{document_part}/{filename_part}"
        return _with_object_storage_prefix(key)

    key = f"admin/documents/{document_part}/{filename_part}"
    return _with_object_storage_prefix(key)


def upload_document(file_path: Path, *, object_key: str, bucket: str | None = None) -> str:
    bucket = bucket or settings.object_storage_bucket
    ensure_bucket(bucket)
    client = get_s3_client()
    client.upload_file(str(file_path), bucket, object_key)
    return object_key


def download_object(object_key: str, *, dest_path: Path, bucket: str | None = None) -> Path:
    bucket = bucket or settings.object_storage_bucket
    client = get_s3_client()
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    client.download_file(bucket, object_key, str(dest_path))
    return dest_path


def generate_presigned_url(object_key: str, *, bucket: str | None = None, expires_in: int = 3600) -> str:
    bucket = bucket or settings.object_storage_bucket
    client = get_s3_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": object_key},
        ExpiresIn=expires_in,
    )


def delete_object(object_key: str, *, bucket: str | None = None) -> None:
    bucket = bucket or settings.object_storage_bucket
    client = get_s3_client()
    client.delete_object(Bucket=bucket, Key=object_key)


def _with_object_storage_prefix(object_key: str) -> str:
    prefix = settings.object_storage_prefix.strip("/")
    if not prefix:
        return object_key
    if object_key == prefix or object_key.startswith(f"{prefix}/"):
        return object_key
    return f"{prefix}/{object_key}"


def _safe_object_key_part(value: str | None, *, default: str, max_bytes: int = MAX_OBJECT_KEY_PART_BYTES) -> str:
    if not value:
        return default
    text = _sanitize_path_segment(value)
    invalid_markers = {"의뢰기관", "담당부서", "부서명", "기관명"}
    if not text or any(marker in text for marker in invalid_markers):
        return default
    if not re.search(r"[0-9A-Za-z가-힣]", text):
        return default
    text = _truncate_utf8(text, max_bytes).strip(" ._")
    if not text or text in {".", ".."}:
        return default
    return text


def _safe_original_filename(filename: str | None) -> str:
    raw = unicodedata.normalize("NFC", filename or "").strip()
    suffix = _safe_source_suffix(raw)
    stem = raw[: -len(Path(raw).suffix)] if Path(raw).suffix else raw
    stem = _sanitize_path_segment(stem).strip(" ._")
    if not stem:
        stem = "source"

    suffix_bytes = len(suffix.encode("utf-8"))
    max_stem_bytes = max(1, MAX_OBJECT_FILENAME_BYTES - suffix_bytes)
    stem = _truncate_utf8(stem, max_stem_bytes).strip(" ._") or "source"
    return f"{stem}{suffix}"


def _safe_source_suffix(filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if re.fullmatch(r"\.[a-z0-9]{1,10}", suffix):
        return suffix
    return ".bin"


def _sanitize_path_segment(value: str) -> str:
    text = unicodedata.normalize("NFC", str(value))
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", text)
    text = re.sub(r"[/\\:|]+", "_", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"_+", "_", text)
    return text


def _truncate_utf8(value: str, max_bytes: int) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= max_bytes:
        return value
    truncated = encoded[:max_bytes]
    while truncated:
        try:
            return truncated.decode("utf-8")
        except UnicodeDecodeError:
            truncated = truncated[:-1]
    return ""
