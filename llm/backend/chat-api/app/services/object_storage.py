from __future__ import annotations

import boto3
from botocore.config import Config

from app.config import settings

def get_object_body(*, object_key:str):
    """RustFS/S3에서 파일 바이너리 스트림을 반환합니다."""
    client = boto3.client(
        "s3",
        endpoint_url=settings.object_storage_url,
        aws_access_key_id=settings.object_storage_key,
        aws_secret_access_key=settings.object_storage_secret,
        region_name=settings.object_storage_region,
        config=Config(signature_version="s3v4"),
    )
    response = client.get_object(
        Bucket=settings.object_storage_bucket,
        Key=object_key,
    )
    return response["Body"]