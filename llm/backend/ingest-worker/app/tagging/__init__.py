"""Build file metadata without inferring administrative attributes from content."""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from pathlib import Path

from app.models.metadata import DocumentMetadata
from app.models.nodes import ParsedNode
from app.utils import sha256_file

_REGION_ALIASES = {
    "제천": "제천시",
    "제천시": "제천시",
    "충북": "충청북도",
    "충청북도": "충청북도",
}


def tag_document_metadata(
    *,
    file_path: Path,
    nodes: list[ParsedNode],
    parser: str,
    original_filename: str | None = None,
    tenant_id: str | None = None,
    organization_code: str | None = None,
    conversation_id: str | None = None,
) -> DocumentMetadata:
    # Keep nodes in the public signature for existing pipeline callers. Business
    # attributes are retired from the active document contract;
    # legacy rule and LLM extractors remain available in their own modules.
    checksum = sha256_file(file_path)
    title = unicodedata.normalize("NFC", original_filename or file_path.name)
    source_ext = Path(original_filename or file_path.name).suffix.lower() or file_path.suffix.lower()
    normalized_tenant_id = _normalize_identity_value(tenant_id)
    normalized_organization_code = _normalize_identity_value(organization_code)
    normalized_conversation_id = _normalize_identity_value(conversation_id)
    identity_context = json.dumps(
        {
            "conversation_id": normalized_conversation_id,
            "organization_code": normalized_organization_code,
            "source_kind": "conversation" if normalized_conversation_id else "admin",
            "tenant_id": normalized_tenant_id,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    identity_seed = f"ingest-document:v2:{identity_context}:{checksum}:{title}"

    return DocumentMetadata(
        document_id=str(uuid.uuid5(uuid.NAMESPACE_URL, identity_seed)),
        document_title=title,
        source_path=str(file_path),
        source_type=source_ext.lstrip(".") or "unknown",
        checksum=checksum,
        parser=parser,
        tenant_id=normalized_tenant_id,
        organization_code=normalized_organization_code,
        is_conversation=normalized_conversation_id is not None,
        conversation_id=normalized_conversation_id,
        data_source_type=_infer_data_source_type(source_ext),
    )


def _normalize_identity_value(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(unicodedata.normalize("NFC", str(value)).strip().split())
    return normalized or None


def _infer_data_source_type(ext: str) -> str:
    if ext in {".csv", ".xls", ".xlsx"}:
        return "statistics"
    return "document"


def normalize_region(value: str | None) -> str | None:
    if not value:
        return None
    normalized = " ".join(value.strip().split())
    return _REGION_ALIASES.get(normalized, normalized)


def _clean_department(value: str | None) -> str | None:
    if not value:
        return None
    text = " ".join(value.strip().split())
    invalid_markers = {"의뢰기관", "담당부서", "부서명", "기관명", "unknown"}
    if not text or any(marker in text for marker in invalid_markers):
        return None
    if any(char in text for char in {"|", "\n", "\r", "\t", ":"}):
        return None
    if not re.search(r"[0-9A-Za-z가-힣]", text):
        return None
    if "**" in text or len(text.encode("utf-8")) > 80:
        return None
    return text
