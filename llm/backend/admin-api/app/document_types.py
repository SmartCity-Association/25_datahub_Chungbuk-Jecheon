"""Document kinds that are told apart by ``ingest.documents.data_source_type``.

RAG documents carry admin-chosen free-form categories there (``public_file``
and so on), so the two structured-data kinds below are reserved words: only
their own pipelines may write them, and every other row is a RAG document.
"""

from __future__ import annotations

NL2SQL = "nl2sql"
DATAMART = "datamart"

# Values an upload or metadata PATCH must never set on a RAG document.
RESERVED_DATA_SOURCE_TYPES = frozenset({NL2SQL, DATAMART})

# Kinds that are queried through SQL instead of being chunked into Qdrant, so
# there is no vector index to sync, rebuild or clean up for them.
VECTORLESS_DATA_SOURCE_TYPES = frozenset({NL2SQL, DATAMART})


def is_vectorless(data_source_type: str | None) -> bool:
    return data_source_type in VECTORLESS_DATA_SOURCE_TYPES
