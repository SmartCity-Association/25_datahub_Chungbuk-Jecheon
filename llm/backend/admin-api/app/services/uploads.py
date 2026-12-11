from __future__ import annotations

import os
from pathlib import PurePosixPath

from fastapi import HTTPException, UploadFile, status

from app.config import settings
from app.upload_paths import build_temp_upload_path


def has_pdf_extension(filename: str | None) -> bool:
    return PurePosixPath((filename or "").strip()).suffix.lower() == ".pdf"


def require_pdf_upload(file: UploadFile) -> None:
    if not has_pdf_extension(file.filename):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="PDF files only.",
        )


def is_pdf_object_reference(*, filename: str | None, object_key: str | None) -> bool:
    return has_pdf_extension(filename) and has_pdf_extension((object_key or "").rstrip("/").rsplit("/", 1)[-1])


_DATASET_EXTENSIONS = {".csv", ".xlsx"}


def has_dataset_extension(filename: str | None) -> bool:
    return PurePosixPath((filename or "").strip()).suffix.lower() in _DATASET_EXTENSIONS


async def save_upload_file(file: UploadFile) -> str:
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = build_temp_upload_path(settings.upload_dir, file.filename)
    with open(file_path, "wb") as fp:
        fp.write(await file.read())
    return file_path
