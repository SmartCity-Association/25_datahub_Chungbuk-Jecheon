"""NL2SQL CSV dataset ingest — validation, physical table creation, and metadata.

Fully separate from the PDF/RAG ``process_document`` pipeline: a CSV dataset
never becomes chunks or embeddings, it becomes a queryable Postgres table.
"""
