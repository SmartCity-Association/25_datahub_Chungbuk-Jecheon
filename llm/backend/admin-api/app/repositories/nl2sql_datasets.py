"""Repository for NL2SQL dataset rows (ingest.documents WHERE data_source_type='nl2sql').

Only delete stays pipeline-specific — list/detail/update all go through
DocumentRepository instead, and delete itself is now called from
app.services.documents.DocumentService.physical_delete_document (which
already did its own existence/org-scope check via DocumentRepository before
branching here), not from a dedicated /nl2sql-datasets route anymore.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

DATA_SOURCE_TYPE = "nl2sql"


class NL2SQLDatasetRepository:
    async def delete_dataset(self, db: AsyncSession, document_id: UUID) -> str | None:
        """Drop this dataset's physical table and remove its metadata row in one transaction.

        The caller (DocumentService) cleans up the RustFS-retained original
        first — this only covers the Postgres side. The DROP TABLE and the
        metadata-row DELETE below run in the same transaction as the
        caller's db session, so there's no window where one succeeds
        without the other. Returns the dropped table_name, or None if no
        matching dataset existed.
        """
        result = await db.execute(
            text(
                """
                DELETE FROM ingest.documents
                WHERE document_id = :document_id
                  AND tenant_id = CAST(:tenant_id AS varchar)
                  AND data_source_type = CAST(:data_source_type AS varchar)
                RETURNING table_name
                """
            ),
            {"document_id": document_id, "tenant_id": settings.tenant_id, "data_source_type": DATA_SOURCE_TYPE},
        )
        row = result.mappings().first()
        table_name = row["table_name"] if row else None
        if table_name:
            schema, _, bare_name = table_name.partition(".")
            if not bare_name:
                schema, bare_name = "nl2sql", schema
            quoted = '"' + bare_name.replace('"', '""') + '"'
            await db.execute(text(f"DROP TABLE IF EXISTS {schema}.{quoted}"))
        return table_name
