"""Boto3 client factory for RustFS / S3-compatible object storage."""

from __future__ import annotations

from functools import lru_cache

import boto3
from botocore.client import Config

from app.config import settings


@lru_cache(maxsize=1)
def get_s3_client():
    """Return a cached boto3 S3 client configured for RustFS."""
    return boto3.client(
        "s3",
        endpoint_url=settings.object_storage_url,
        aws_access_key_id=settings.object_storage_key,
        aws_secret_access_key=settings.object_storage_secret,
        config=Config(signature_version="s3v4"),
        region_name="us-east-1",
    )


def ensure_bucket(bucket: str | None = None) -> None:
    """Create the bucket if it does not exist."""
    bucket = bucket or settings.object_storage_bucket
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=bucket)
    except client.exceptions.ClientError:
        client.create_bucket(Bucket=bucket)
