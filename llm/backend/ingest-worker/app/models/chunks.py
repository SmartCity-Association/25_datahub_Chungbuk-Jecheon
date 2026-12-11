from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ChunkRecord:
    chunk_id: str
    document_id: str
    document_title: str
    chunk_index: int
    content: str
    source_type: str
    page_numbers: list[int] = field(default_factory=list)
    section_title: str | None = None
    section_path: list[str] = field(default_factory=list)
    article_number: str | None = None
    is_table: bool = False
    keywords: list[str] = field(default_factory=list)
    tenant_id: str | None = None
    organization_code: str | None = None
    data_source_id: str | None = None
    access_scope: str = "close"
    is_conversation: bool = False
    conversation_id: str | None = None
    data_source_type: str = "document"
    structure_type: str | None = None
    has_numerical_data: bool = False
    table_id: str | None = None
    table_columns: list[str] = field(default_factory=list)
    row_start: int | None = None
    row_end: int | None = None
    chunk_strategy: str | None = None
    chunk_strategy_version: str | None = None
    semantic_threshold: float | None = None
    applied_strategy: str | None = None
    fallback_reason: str | None = None
    fallback_collection: str | None = None
    target_collection: str | None = None
