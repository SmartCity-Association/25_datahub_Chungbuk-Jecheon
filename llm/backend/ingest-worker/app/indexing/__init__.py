"""Indexing — embed chunks, upsert to Qdrant, persist metadata to PostgreSQL."""

from app.indexing.embedder import embed_texts, encode_sparse, encode_sparse_texts
from app.indexing.qdrant_writer import bootstrap_qdrant_collection, upsert_to_qdrant

__all__ = [
    "bootstrap_qdrant_collection",
    "embed_texts",
    "encode_sparse",
    "encode_sparse_texts",
    "upsert_to_qdrant",
]
