from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class DocumentMetadata:
    document_id: str
    document_title: str
    source_path: str
    source_type: str
    checksum: str
    parser: str
    tenant_id: str | None = None
    organization_code: str | None = None
    data_source_id: str | None = None
    access_scope: str = "close"
    is_conversation: bool = False
    conversation_id: str | None = None
    data_source_type: str = "document"
    object_key: str | None = None
    parser_metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
