"""Remove retired Qdrant metadata after deploying compatible readers/writers.

Stop ingestion/admin metadata writes and back up the collection before --apply.
The default invocation only reports the number of points and retired indexes.
This never recreates points or vectors, or changes ACL/core payload fields.
"""

from __future__ import annotations

import argparse
import json

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.config import settings
from app.models.retired_metadata import BUSINESS_FIELDS, PARSER_BUSINESS_KEYS


def cleanup(client: QdrantClient, collection: str, *, apply: bool = False) -> dict:
    info = client.get_collection(collection)
    indexes = [key for key in info.payload_schema if key in BUSINESS_FIELDS]
    before = client.count(collection_name=collection, exact=True).count
    report = {"collection": collection, "points": before, "retired_indexes": indexes, "applied": apply}
    if not apply:
        return report
    # Delete only allowlisted keys; never use clear_payload or overwrite_payload.
    client.delete_payload(
        collection_name=collection,
        keys=[*BUSINESS_FIELDS, *(f"parser_metadata.{key}" for key in PARSER_BUSINESS_KEYS)],
        points=qm.Filter(),
        wait=True,
    )
    for key in indexes:
        client.delete_payload_index(collection_name=collection, field_name=key, wait=True)
    after = client.count(collection_name=collection, exact=True).count
    if before != after:
        raise RuntimeError("Point count changed during cleanup; ensure collection writers are stopped")
    report["points_after"] = after
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection", default=settings.qdrant_collection)
    parser.add_argument("--apply", action="store_true", help="Remove retired payload keys and indexes")
    args = parser.parse_args(argv)
    with QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port) as client:
        print(json.dumps(cleanup(client, args.collection, apply=args.apply), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
