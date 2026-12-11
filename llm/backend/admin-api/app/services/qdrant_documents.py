from __future__ import annotations

from uuid import UUID

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.config import settings


class QdrantDocumentClient:
    def __init__(self, *, host: str | None = None, port: int | None = None, collection: str | None = None) -> None:
        self.host = host or settings.qdrant_host
        self.port = port or settings.qdrant_port
        self.collection = collection or settings.qdrant_collection

    def set_document_search_state(self, document_id: UUID, *, search_active: bool, status: str) -> dict:
        client = QdrantClient(host=self.host, port=self.port)
        try:
            result = client.set_payload(
                collection_name=self.collection,
                payload={"search_active": search_active, "status": status},
                points=self._document_filter(document_id),
                wait=True,
            )
            operation_status = str(getattr(result, "status", "") or "").lower().rsplit(".", 1)[-1]
            if operation_status != "completed":
                raise RuntimeError(f"Qdrant metadata update incomplete: {operation_status or 'unknown'}")
            return {
                "collection": self.collection,
                "document_id": str(document_id),
                "search_active": search_active,
                "status": status,
                "operation_id": getattr(result, "operation_id", None),
                "operation_status": str(getattr(result, "status", "")) or None,
            }
        finally:
            client.close()

    def set_document_metadata(self, document_id: UUID, payload: dict) -> dict:
        client = QdrantClient(host=self.host, port=self.port)
        try:
            document_filter = self._document_filter(document_id)
            matched_points = client.count(
                collection_name=self.collection,
                count_filter=document_filter,
                exact=True,
            ).count
            if matched_points <= 0:
                raise LookupError(f"Qdrant points not found for document_id={document_id}")
            result = client.set_payload(
                collection_name=self.collection,
                payload=payload,
                points=document_filter,
                wait=True,
            )
            return {
                "collection": self.collection,
                "document_id": str(document_id),
                "matched_points": matched_points,
                "payload_keys": sorted(payload.keys()),
                "operation_id": getattr(result, "operation_id", None),
                "operation_status": str(getattr(result, "status", "")) or None,
            }
        finally:
            client.close()

    def delete_document_points(self, document_id: UUID) -> dict:
        client = QdrantClient(host=self.host, port=self.port)
        try:
            result = client.delete(
                collection_name=self.collection,
                points_selector=self._document_filter(document_id),
                wait=True,
            )
            return {
                "collection": self.collection,
                "document_id": str(document_id),
                "operation_id": getattr(result, "operation_id", None),
                "operation_status": str(getattr(result, "status", "")) or None,
                "deleted": True,
            }
        finally:
            client.close()

    @staticmethod
    def _document_filter(document_id: UUID) -> qm.Filter:
        return qm.Filter(
            must=[
                qm.FieldCondition(
                    key="document_id",
                    match=qm.MatchValue(value=str(document_id)),
                )
            ]
        )


qdrant_document_client = QdrantDocumentClient()
