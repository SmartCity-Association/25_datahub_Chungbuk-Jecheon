#!/usr/bin/env python3
"""Inventory or reset one tenant's reingestable document data.

Run this script inside the tenant ingest-worker image.  Dry-run inventory is
the default.  Destructive execution requires exact preflight counts and an
explicit acknowledgement that no backup will be created by this tool.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import quote

TENANT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
HOST_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,253}$")


class ResetError(RuntimeError):
    """Raised when a cutover safety condition is not satisfied."""


@dataclass(frozen=True)
class RuntimeConfig:
    tenant_id: str
    target_host: str
    database_url: str
    qdrant_host: str
    qdrant_port: int
    qdrant_collection: str
    object_storage_url: str
    object_storage_key: str
    object_storage_secret: str
    object_storage_bucket: str
    object_storage_prefix: str
    redis_url: str
    celery_broker_url: str
    celery_result_backend: str
    ingest_queue_name: str


@dataclass(frozen=True)
class Inventory:
    documents: int
    chunks: int
    other_tenant_documents: int
    other_tenant_chunks: int
    message_file_refs: int
    qdrant_points: int
    rustfs_objects: int
    redis_progress_keys: int
    redis_ingest_job_keys: int
    celery_result_keys: int
    queued_ingest_tasks: int


@dataclass(frozen=True)
class ExpectedCounts:
    documents: int
    chunks: int
    qdrant_points: int
    rustfs_objects: int


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ResetError(f"required environment variable is missing: {name}")
    return value


def config_from_env(*, tenant_id: str, target_host: str) -> RuntimeConfig:
    if not TENANT_ID_PATTERN.fullmatch(tenant_id):
        raise ResetError("invalid tenant_id")
    if not HOST_PATTERN.fullmatch(target_host):
        raise ResetError("invalid target_host")

    postgres_host = _required_env("POSTGRES_HOST")
    postgres_port = int(os.environ.get("POSTGRES_PORT", "5432"))
    postgres_db = _required_env("POSTGRES_DB")
    postgres_user = _required_env("POSTGRES_USER")
    postgres_password = _required_env("POSTGRES_PASSWORD")
    database_url = (
        f"postgresql://{quote(postgres_user, safe='')}:{quote(postgres_password, safe='')}"
        f"@{postgres_host}:{postgres_port}/{postgres_db}"
    )

    redis_host = _required_env("REDIS_HOST")
    redis_port = int(os.environ.get("REDIS_PORT", "6379"))
    redis_password = os.environ.get("REDIS_PASSWORD", "")
    redis_url = (
        f"redis://:{quote(redis_password, safe='')}@{redis_host}:{redis_port}/0"
        if redis_password
        else f"redis://{redis_host}:{redis_port}/0"
    )

    return RuntimeConfig(
        tenant_id=tenant_id,
        target_host=target_host,
        database_url=database_url,
        qdrant_host=_required_env("QDRANT_HOST"),
        qdrant_port=int(os.environ.get("QDRANT_PORT", "6333")),
        qdrant_collection=_required_env("QDRANT_COLLECTION"),
        object_storage_url=_required_env("OBJECT_STORAGE_URL"),
        object_storage_key=_required_env("OBJECT_STORAGE_KEY"),
        object_storage_secret=_required_env("OBJECT_STORAGE_SECRET"),
        object_storage_bucket=_required_env("OBJECT_STORAGE_BUCKET"),
        object_storage_prefix=os.environ.get("OBJECT_STORAGE_PREFIX", "").strip("/"),
        redis_url=redis_url,
        celery_broker_url=_required_env("CELERY_BROKER_URL"),
        celery_result_backend=_required_env("CELERY_RESULT_BACKEND"),
        ingest_queue_name=_required_env("INGEST_QUEUE_NAME"),
    )


def _postgres_connection(config: RuntimeConfig):
    import psycopg2

    return psycopg2.connect(config.database_url)


def _qdrant_client(config: RuntimeConfig):
    from qdrant_client import QdrantClient

    return QdrantClient(host=config.qdrant_host, port=config.qdrant_port, timeout=20)


def _s3_client(config: RuntimeConfig):
    import boto3

    return boto3.client(
        "s3",
        endpoint_url=config.object_storage_url,
        aws_access_key_id=config.object_storage_key,
        aws_secret_access_key=config.object_storage_secret,
    )


def _redis_client(url: str):
    import redis

    return redis.Redis.from_url(url, decode_responses=True)


def _scan_count(client: Any, pattern: str) -> int:
    return sum(1 for _ in client.scan_iter(match=pattern))


def _postgres_inventory(config: RuntimeConfig) -> tuple[int, int, int, int, int]:
    sql = """
        WITH target_documents AS (
            SELECT document_id::text AS document_id
            FROM ingest.documents
            WHERE tenant_id = %s
        )
        SELECT
            (SELECT count(*) FROM target_documents),
            (SELECT count(*) FROM ingest.chunks WHERE tenant_id = %s),
            (SELECT count(*) FROM ingest.documents WHERE tenant_id IS DISTINCT FROM %s),
            (SELECT count(*) FROM ingest.chunks WHERE tenant_id IS DISTINCT FROM %s),
            (
                SELECT count(*)
                FROM public.chat_messages AS message
                WHERE EXISTS (
                    SELECT 1
                    FROM jsonb_array_elements(
                        CASE
                            WHEN jsonb_typeof(message.files) = 'array' THEN message.files
                            ELSE '[]'::jsonb
                        END
                    ) AS attached_file
                    JOIN target_documents AS target
                      ON attached_file->>'document_id' = target.document_id
                )
            )
    """
    with _postgres_connection(config) as connection, connection.cursor() as cursor:
        cursor.execute(
            sql,
            (config.tenant_id, config.tenant_id, config.tenant_id, config.tenant_id),
        )
        row = cursor.fetchone()
    if row is None:
        raise ResetError("PostgreSQL inventory returned no row")
    return int(row[0]), int(row[1]), int(row[2]), int(row[3]), int(row[4])


def _qdrant_points(config: RuntimeConfig) -> int:
    client = _qdrant_client(config)
    try:
        if not client.collection_exists(config.qdrant_collection):
            return 0
        return int(client.get_collection(config.qdrant_collection).points_count or 0)
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


def _iter_object_keys(config: RuntimeConfig, client: Any) -> Iterable[str]:
    paginator = client.get_paginator("list_objects_v2")
    kwargs: dict[str, str] = {"Bucket": config.object_storage_bucket}
    if config.object_storage_prefix:
        kwargs["Prefix"] = f"{config.object_storage_prefix}/"
    for page in paginator.paginate(**kwargs):
        for item in page.get("Contents", []):
            key = item.get("Key")
            if isinstance(key, str) and key:
                yield key


def _rustfs_objects(config: RuntimeConfig) -> int:
    return sum(1 for _ in _iter_object_keys(config, _s3_client(config)))


def collect_inventory(config: RuntimeConfig) -> Inventory:
    documents, chunks, other_documents, other_chunks, message_file_refs = (
        _postgres_inventory(config)
    )
    app_redis = _redis_client(config.redis_url)
    broker_redis = _redis_client(config.celery_broker_url)
    result_redis = _redis_client(config.celery_result_backend)
    try:
        return Inventory(
            documents=documents,
            chunks=chunks,
            other_tenant_documents=other_documents,
            other_tenant_chunks=other_chunks,
            message_file_refs=message_file_refs,
            qdrant_points=_qdrant_points(config),
            rustfs_objects=_rustfs_objects(config),
            redis_progress_keys=_scan_count(app_redis, "task:progress:*"),
            redis_ingest_job_keys=_scan_count(
                app_redis, "chat:conversation-file-job:*"
            ),
            celery_result_keys=_scan_count(result_redis, "celery-task-meta-*"),
            queued_ingest_tasks=int(broker_redis.llen(config.ingest_queue_name)),
        )
    finally:
        app_redis.close()
        broker_redis.close()
        result_redis.close()


def validate_apply(
    *,
    config: RuntimeConfig,
    inventory: Inventory,
    expected_host: str,
    expected: ExpectedCounts,
    confirmation: str,
    no_backup_acknowledged: bool,
) -> None:
    if config.target_host != expected_host:
        raise ResetError(
            f"host mismatch: expected {expected_host}, got {config.target_host}"
        )
    if inventory.queued_ingest_tasks != 0:
        raise ResetError(
            "ingest queue is not empty; stop writers and drain the queue first"
        )
    if inventory.other_tenant_documents or inventory.other_tenant_chunks:
        raise ResetError("database contains another tenant's document data")
    if not no_backup_acknowledged:
        raise ResetError("this tool creates no backup; pass --no-backup-acknowledged")
    required_confirmation = f"DELETE-{config.tenant_id}-DOCUMENTS"
    if confirmation != required_confirmation:
        raise ResetError(f"confirmation must be exactly {required_confirmation}")

    actual = ExpectedCounts(
        documents=inventory.documents,
        chunks=inventory.chunks,
        qdrant_points=inventory.qdrant_points,
        rustfs_objects=inventory.rustfs_objects,
    )
    if actual != expected:
        raise ResetError(
            f"inventory mismatch: expected={asdict(expected)} actual={asdict(actual)}"
        )


def _delete_qdrant(config: RuntimeConfig) -> None:
    client = _qdrant_client(config)
    try:
        if client.collection_exists(
            config.qdrant_collection
        ) and not client.delete_collection(config.qdrant_collection):
            raise ResetError("Qdrant collection deletion was not acknowledged")
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()


def _delete_rustfs(config: RuntimeConfig) -> None:
    client = _s3_client(config)
    batch: list[dict[str, str]] = []
    for key in _iter_object_keys(config, client):
        batch.append({"Key": key})
        if len(batch) == 1000:
            response = client.delete_objects(
                Bucket=config.object_storage_bucket,
                Delete={"Objects": batch, "Quiet": True},
            )
            if response.get("Errors"):
                raise ResetError("RustFS reported object deletion errors")
            batch = []
    if batch:
        response = client.delete_objects(
            Bucket=config.object_storage_bucket,
            Delete={"Objects": batch, "Quiet": True},
        )
        if response.get("Errors"):
            raise ResetError("RustFS reported object deletion errors")


def _delete_matching_keys(client: Any, pattern: str) -> int:
    deleted = 0
    batch: list[Any] = []
    for key in client.scan_iter(match=pattern):
        batch.append(key)
        if len(batch) == 500:
            deleted += int(client.delete(*batch))
            batch = []
    if batch:
        deleted += int(client.delete(*batch))
    return deleted


def _delete_redis_state(config: RuntimeConfig) -> None:
    app_redis = _redis_client(config.redis_url)
    broker_redis = _redis_client(config.celery_broker_url)
    try:
        _delete_matching_keys(app_redis, "chat:conversation-file-job:*")
        broker_redis.delete(config.ingest_queue_name)
    finally:
        app_redis.close()
        broker_redis.close()


def _delete_postgres(config: RuntimeConfig) -> None:
    sql = """
        WITH target_documents AS (
            SELECT document_id::text AS document_id, data_source_id
            FROM ingest.documents
            WHERE tenant_id = %(tenant_id)s
        ), cleared_messages AS (
            UPDATE public.chat_messages AS message
            SET files = NULL
            WHERE EXISTS (
                SELECT 1
                FROM jsonb_array_elements(
                    CASE
                        WHEN jsonb_typeof(message.files) = 'array' THEN message.files
                        ELSE '[]'::jsonb
                    END
                ) AS attached_file
                JOIN target_documents AS target
                  ON attached_file->>'document_id' = target.document_id
            )
            RETURNING 1
        ), reset_source_counts AS (
            UPDATE admin.data_sources AS data_source
            SET document_count = 0, updated_at = now()
            WHERE data_source.id IN (
                SELECT DISTINCT data_source_id
                FROM target_documents
                WHERE data_source_id IS NOT NULL
            )
            RETURNING 1
        )
        DELETE FROM ingest.documents
        WHERE tenant_id = %(tenant_id)s
    """
    with _postgres_connection(config) as connection, connection.cursor() as cursor:
        cursor.execute(sql, {"tenant_id": config.tenant_id})


def apply_reset(config: RuntimeConfig) -> Inventory:
    # External stores are removed first.  PostgreSQL remains the fail-closed
    # migration guard until every other destructive step has succeeded.
    _delete_qdrant(config)
    _delete_rustfs(config)
    _delete_redis_state(config)
    _delete_postgres(config)
    after = collect_inventory(config)
    if any(
        (
            after.documents,
            after.chunks,
            after.other_tenant_documents,
            after.other_tenant_chunks,
            after.message_file_refs,
            after.qdrant_points,
            after.rustfs_objects,
            after.redis_ingest_job_keys,
            after.queued_ingest_tasks,
        )
    ):
        raise ResetError(f"reset verification failed: {asdict(after)}")
    return after


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--target-host", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-host")
    parser.add_argument("--expected-documents", type=int)
    parser.add_argument("--expected-chunks", type=int)
    parser.add_argument("--expected-qdrant-points", type=int)
    parser.add_argument("--expected-rustfs-objects", type=int)
    parser.add_argument("--confirm", default="")
    parser.add_argument("--no-backup-acknowledged", action="store_true")
    return parser


def _required_expected(args: argparse.Namespace) -> ExpectedCounts:
    values = {
        "documents": args.expected_documents,
        "chunks": args.expected_chunks,
        "qdrant_points": args.expected_qdrant_points,
        "rustfs_objects": args.expected_rustfs_objects,
    }
    missing = [name for name, value in values.items() if value is None]
    if not args.expected_host:
        missing.append("expected_host")
    if missing:
        raise ResetError(f"apply requires exact expected values: {', '.join(missing)}")
    if any(int(value) < 0 for value in values.values()):
        raise ResetError("expected counts must be non-negative")
    return ExpectedCounts(**{name: int(value) for name, value in values.items()})


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        config = config_from_env(tenant_id=args.tenant_id, target_host=args.target_host)
        before = collect_inventory(config)
        print(
            json.dumps(
                {"mode": "apply" if args.apply else "dry-run", **asdict(before)},
                sort_keys=True,
            )
        )
        if not args.apply:
            return 0

        expected = _required_expected(args)
        validate_apply(
            config=config,
            inventory=before,
            expected_host=args.expected_host,
            expected=expected,
            confirmation=args.confirm,
            no_backup_acknowledged=args.no_backup_acknowledged,
        )
        after = apply_reset(config)
        print(json.dumps({"mode": "applied", **asdict(after)}, sort_keys=True))
        return 0
    except ResetError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - redact client/connection details
        print(f"ERROR: document reset failed ({type(exc).__name__})", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
