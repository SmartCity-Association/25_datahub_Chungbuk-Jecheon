"""Ensure the tenant object storage bucket exists.

Examples:
    cd backend/ingest-worker && uv run python -m app.cli.bootstrap_storage
    uv run python -m app.cli.bootstrap_storage --bucket sc-chungbuk-documents
"""

from __future__ import annotations

import argparse
import logging
import sys

from app.config import settings
from app.storage.client import ensure_bucket, get_s3_client

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ensure the tenant RustFS/S3 bucket exists.",
    )
    parser.add_argument(
        "--bucket",
        default=None,
        help=f"Bucket name (default: {settings.object_storage_bucket} from env).",
    )
    parser.add_argument(
        "--skip-write-check",
        action="store_true",
        help="Only ensure the bucket exists; skip tenant prefix write/read/delete verification.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    bucket = args.bucket or settings.object_storage_bucket
    ensure_bucket(bucket)
    prefix = settings.object_storage_prefix.strip("/")
    if not args.skip_write_check:
        _verify_tenant_prefix(bucket=bucket, prefix=prefix)
    suffix = f" prefix={prefix!r}" if prefix else ""
    print(f"OK - object storage bucket {bucket!r} is ready.{suffix}", file=sys.stderr)
    return 0


def _verify_tenant_prefix(*, bucket: str, prefix: str) -> None:
    client = get_s3_client()
    key_prefix = f"{prefix}/" if prefix else ""
    key = f"{key_prefix}.bootstrap/storage-check.txt"
    payload = f"tenant_id={settings.tenant_id}\nbucket={bucket}\n".encode("utf-8")
    client.put_object(Bucket=bucket, Key=key, Body=payload)
    response = client.get_object(Bucket=bucket, Key=key)
    body = response["Body"].read()
    if body != payload:
        raise RuntimeError(f"Object storage verification failed for s3://{bucket}/{key}")
    client.delete_object(Bucket=bucket, Key=key)


if __name__ == "__main__":
    raise SystemExit(main())
