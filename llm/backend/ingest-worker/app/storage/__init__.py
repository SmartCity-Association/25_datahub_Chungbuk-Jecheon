"""Object storage client for RustFS (S3-compatible)."""

from app.storage.client import get_s3_client
from app.storage.operations import delete_object, download_object, generate_presigned_url, upload_document

__all__ = [
    "delete_object",
    "download_object",
    "generate_presigned_url",
    "get_s3_client",
    "upload_document",
]
