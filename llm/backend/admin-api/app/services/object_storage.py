from __future__ import annotations

from urllib.parse import quote

import boto3
from botocore.config import Config

from app.config import settings


def generate_presigned_download_url(
    *,
    object_key: str,
    filename: str | None = None,
    expires_in: int | None = None,
) -> str:
    """Generate a RustFS/S3-compatible presigned GET URL."""
    client = boto3.client(
        "s3",
        endpoint_url=settings.object_storage_public_url,
        aws_access_key_id=settings.object_storage_key,
        aws_secret_access_key=settings.object_storage_secret,
        region_name=settings.object_storage_region,
        config=Config(signature_version="s3v4"),
    )
    params = {
        "Bucket": settings.object_storage_bucket,
        "Key": object_key,
    }
    if filename:
        encoded_filename = quote(filename)
        params["ResponseContentDisposition"] = f"attachment; filename*=UTF-8''{encoded_filename}"
    return client.generate_presigned_url(
        "get_object",
        Params=params,
        ExpiresIn=expires_in or settings.document_download_expires_seconds,
    )


def delete_object(*, object_key: str) -> dict:
    """Delete one RustFS/S3-compatible object."""
    client = boto3.client(
        "s3",
        endpoint_url=settings.object_storage_url,
        aws_access_key_id=settings.object_storage_key,
        aws_secret_access_key=settings.object_storage_secret,
        region_name=settings.object_storage_region,
        config=Config(signature_version="s3v4"),
    )
    client.delete_object(Bucket=settings.object_storage_bucket, Key=object_key)
    return {
        "bucket": settings.object_storage_bucket,
        "object_key": object_key,
        "deleted": True,
    }
