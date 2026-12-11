from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, File, HTTPException, Path, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ingest_worker_client import (
    dispatch_batch_ingest,
    dispatch_ingest,
    dispatch_parse_preview,
    get_job_status,
    get_task_progress,
    get_task_status,
)
from app.ingest_worker_client import (
    get_batch_status as get_batch_job_status,
)
from app.security.admin_auth import require_admin_roles
from app.services.uploads import is_pdf_object_reference, require_pdf_upload, save_upload_file

router = APIRouter(dependencies=[Depends(require_admin_roles("admin", "owner", "super_admin"))])


class BatchManifestItem(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "object_key": "raw/2026/jecheon/sample.pdf",
                    "filename": "sample.pdf",
                    "content_type": "application/pdf",
                    "checksum": "optional-sha256",
                    "data_source_id": "11111111-1111-1111-1111-111111111111",
                    "data_source_type": "public_file",
                    "access_scope": "close",
                }
            ]
        }
    )

    object_key: str = Field(
        ...,
        min_length=1,
        description=(
            "RustFS/object storage에 저장된 원본 문서 key입니다. worker는 이 값을 이용해 원본을 다운로드합니다."
        ),
        examples=["raw/2026/jecheon/sample.pdf"],
    )
    filename: str = Field(
        ...,
        min_length=1,
        description="사용자에게 보여줄 원본 파일명입니다. 확장자 기반 parser 선택에도 사용됩니다.",
        examples=["sample.pdf"],
    )
    content_type: str | None = Field(
        default="application/octet-stream",
        description="원본 문서 MIME type입니다. 알 수 없으면 `application/octet-stream`을 사용합니다.",
        examples=["application/pdf"],
    )
    checksum: str | None = Field(
        default=None,
        description="원본 파일 무결성 확인용 checksum입니다. 현재는 metadata로 전달하며 필수값은 아닙니다.",
        examples=["optional-sha256"],
    )
    data_source_id: str | None = Field(
        default=None,
        description="admin.data_sources.id입니다. 전달하면 ingest metadata와 Qdrant payload에 연결됩니다.",
        examples=["11111111-1111-1111-1111-111111111111"],
    )
    data_source_type: str | None = Field(
        default=None,
        description="출처 유형입니다. 예: public_file, public_api, administrative_data, document, local.",
        examples=["public_file"],
    )
    access_scope: Literal["open", "close"] | None = Field(
        default=None,
        description="검색 공개 범위입니다. open 또는 close를 전달하며 생략하면 close로 저장합니다.",
        examples=["close"],
    )
    document_title: str | None = Field(default=None, description="문서 제목 metadata override입니다.")

    @model_validator(mode="after")
    def validate_pdf_object(self):
        if not is_pdf_object_reference(filename=self.filename, object_key=self.object_key):
            raise ValueError("filename and object_key must reference PDF files")
        return self


class BatchManifestRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "items": [
                        {
                            "object_key": "raw/2026/jecheon/sample1.pdf",
                            "filename": "sample1.pdf",
                            "content_type": "application/pdf",
                        },
                        {
                            "object_key": "raw/2026/jecheon/sample2.pdf",
                            "filename": "sample2.pdf",
                            "content_type": "application/pdf",
                        },
                    ]
                }
            ]
        }
    )

    items: list[BatchManifestItem] = Field(
        ...,
        min_length=1,
        description="처리할 원본 문서 목록입니다. 각 item은 RustFS object_key를 반드시 포함해야 합니다.",
    )


@router.post(
    "/upload/",
    status_code=status.HTTP_202_ACCEPTED,
    summary="단일 문서 업로드 후 수집 작업 시작",
    description="""
단일 문서를 업로드하고 ingest-worker의 문서 처리 작업을 큐에 등록합니다.

처리 흐름:

1. admin-api가 업로드 파일을 임시 디렉터리에 저장합니다.
2. Celery task에 `file_path`, `filename`, `content_type`을 전달합니다.
3. ingest-worker가 parser, cleaning, tagging, chunking, embedding, indexing을 수행합니다.
4. pipeline 내부에서 원본 문서를 RustFS에 업로드하고 metadata에 저장합니다.
5. worker 처리 완료 후 임시 파일을 정리합니다.

사용 기준:

- 1개 문서 단위 검증 또는 소량 수동 업로드에 사용합니다.
- 운영 대량 batch는 이 API가 아니라 `/datasources/ingest/batch/manifest` 사용을 권장합니다.
""",
    response_description="큐에 등록된 ingest 작업 ID와 업로드 파일 기본 정보",
)
async def upload_document(
    file: Annotated[
        UploadFile,
        File(
            ...,
            description="처리할 PDF 파일입니다.",
        ),
    ],
):
    require_pdf_upload(file)
    file_path = await save_upload_file(file)

    result = dispatch_ingest(
        file_path=file_path,
        filename=file.filename or "unknown",
        content_type=file.content_type or "application/octet-stream",
    )

    return {
        "job_id": result.id,
        "filename": file.filename,
        "content_type": file.content_type,
        "status": "queued",
    }


@router.post(
    "/batch/",
    status_code=status.HTTP_202_ACCEPTED,
    summary="개발/스모크용 multipart batch 시작",
    description="""
여러 파일을 multipart로 업로드해 batch ingest 작업을 시작합니다.

처리 흐름:

1. admin-api가 각 업로드 파일을 임시 디렉터리에 저장합니다.
2. 파일별 `file_path`, `filename`, `content_type` 목록을 만듭니다.
3. 목록 전체를 ingest-worker batch Celery task로 전달합니다.
4. worker는 각 파일을 단일 문서 pipeline과 같은 방식으로 처리합니다.

사용 기준:

- 개발 중 여러 문서 smoke test를 빠르게 돌릴 때 사용합니다.
- 운영 대량 batch에는 권장하지 않습니다.
- 운영에서는 파일 재업로드 비용을 줄이기 위해 `/datasources/ingest/batch/manifest`를 사용합니다.
""",
    response_description="큐에 등록된 batch 작업 ID와 파일 개수",
)
async def start_batch(
    files: Annotated[
        list[UploadFile],
        File(
            ...,
            description="개발/스모크 테스트용 batch 파일 목록입니다. 운영 대량 배치는 manifest API를 사용합니다.",
        ),
    ],
):
    for file in files:
        require_pdf_upload(file)

    file_entries = []
    for f in files:
        file_path = await save_upload_file(f)
        file_entries.append(
            {
                "file_path": file_path,
                "filename": f.filename or "unknown",
                "content_type": f.content_type or "application/octet-stream",
            }
        )

    result = dispatch_batch_ingest(file_entries=file_entries)

    return {
        "job_id": result.id,
        "total_files": len(file_entries),
        "status": "queued",
    }


@router.post(
    "/batch/manifest",
    status_code=status.HTTP_202_ACCEPTED,
    summary="운영용 manifest batch 시작",
    description="""
RustFS/object storage에 이미 저장된 원본 문서 목록으로 운영 batch ingest 작업을 시작합니다.

이 API는 파일을 다시 업로드하지 않습니다. 요청 body에는 `object_key`, `filename`, `content_type`을 담은
manifest만 전달합니다. ingest-worker는 각 `object_key`를 이용해 RustFS에서 원본 파일을 다운로드하고,
pipeline에는 기존 `object_key`를 metadata로 유지합니다.

사용 기준:

- 새벽 batch처럼 1,000-10,000건 수준의 대량 문서를 처리할 때 사용합니다.
- `/datasources/ingest/upload`나 multipart batch보다 운영 기준에 가깝습니다.
- 실패 item만 재처리하려면 `/datasources/ingest/batch/{job_id}/retry-failed`를 사용합니다.
""",
    response_description="큐에 등록된 manifest batch 작업 ID와 item 개수",
)
async def start_manifest_batch(
    manifest: Annotated[
        BatchManifestRequest,
        Body(
            ...,
            description="RustFS/object storage에 이미 저장된 원본 문서 object_key 목록입니다.",
        ),
    ],
):
    file_entries = [_manifest_item_to_file_entry(item, source="manifest") for item in manifest.items]
    result = dispatch_batch_ingest(file_entries=file_entries)

    return {
        "job_id": result.id,
        "total_files": len(file_entries),
        "status": "queued",
        "source": "manifest",
    }


@router.post(
    "/batch/{job_id}/retry-failed",
    status_code=status.HTTP_202_ACCEPTED,
    summary="실패한 manifest item만 재시도",
    description="""
기존 batch 결과에서 실패한 문서 중 `object_key`가 남아 있는 항목만 골라 새 batch로 다시 등록합니다.

재시도 기준:

- 문서 결과의 `status`가 `failed`여야 합니다.
- 해당 문서에 `object_key`가 있어야 합니다.
- 새 batch payload에는 `source=retry_failed`와 `parent_job_id`가 포함됩니다.

주의:

- multipart batch로 업로드된 임시 파일 기반 실패 항목은 object_key가 없을 수 있어 재시도 대상에서 제외됩니다.
- 재시도 가능한 항목이 없으면 400 응답을 반환합니다.
""",
    response_description="새로 생성된 재시도 batch 작업 ID",
)
async def retry_failed_batch(
    job_id: Annotated[
        str,
        Path(..., description="재시도할 원본 batch 작업 ID입니다.", examples=["batch-task-id"]),
    ],
):
    batch_status = get_batch_job_status(job_id)
    retry_entries = _retryable_failed_file_entries(batch_status.get("documents") or [], parent_job_id=job_id)
    if not retry_entries:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="object_key가 남아 있는 실패 문서가 없어 재시도할 수 없습니다.",
        )

    result = dispatch_batch_ingest(file_entries=retry_entries)
    return {
        "job_id": result.id,
        "total_files": len(retry_entries),
        "status": "queued",
        "source": "retry_failed",
        "parent_job_id": job_id,
    }


@router.get(
    "/batch/{job_id}",
    summary="batch 작업 상태 조회",
    description="""
batch 작업의 현재 상태와 문서별 처리 결과를 조회합니다.

조회 기준:

- Celery result backend의 batch 결과를 우선 확인합니다.
- worker가 Redis에 기록한 progress가 있으면 함께 반환됩니다.
- 이번 구현에서는 별도 `batch_jobs`, `batch_items` DB 테이블을 만들지 않습니다.
""",
    response_description="batch 작업 상태와 문서별 처리 결과",
)
async def get_batch_status(
    job_id: Annotated[str, Path(..., description="조회할 batch 작업 ID입니다.", examples=["batch-task-id"])],
):
    return get_batch_job_status(job_id)


@router.get(
    "/status/{job_id}",
    summary="단일 작업 상태와 progress 조회",
    description="""
Celery 작업 상태와 Redis progress를 함께 조회합니다.

사용 기준:

- upload 또는 parse-preview처럼 단일 Celery job ID를 받은 뒤 상태를 확인합니다.
- Redis progress가 남아 있으면 `progress` 필드를 응답에 추가합니다.
- Redis progress는 영구 이력이 아니며, 현재 기준 TTL은 7일입니다.
""",
    response_description="Celery 작업 상태와 Redis progress",
)
async def job_status(
    job_id: Annotated[str, Path(..., description="조회할 Celery 작업 ID입니다.", examples=["task-id"])],
):
    status_info = get_job_status(job_id)
    progress = get_task_progress(job_id)
    if progress:
        status_info["progress"] = progress
    return status_info


@router.post(
    "/debug/parse-preview/",
    status_code=status.HTTP_202_ACCEPTED,
    summary="문서 저장 없이 parser preview 작업 시작",
    description="""
업로드한 파일을 실제 색인 저장까지 보내지 않고 parser/clean/tag/chunk 단계까지만 실행합니다.

사용 기준:

- parser가 문서 내용을 어느 정도 추출하는지 빠르게 확인할 때 사용합니다.
- Qdrant upsert나 metadata 저장 전 단계의 결과를 확인하는 개발용 API입니다.
- 운영 ingest 결과를 만들기 위한 API가 아닙니다.
""",
    response_description="큐에 등록된 preview 작업 ID와 파일 정보",
)
async def start_parse_preview(
    file: Annotated[
        UploadFile,
        File(
            ...,
            description="preview로 확인할 문서 파일입니다. 실제 지식베이스 저장은 수행하지 않습니다.",
        ),
    ],
):
    require_pdf_upload(file)
    file_path = await save_upload_file(file)

    result = dispatch_parse_preview(
        file_path=file_path,
        filename=file.filename or "unknown",
        content_type=file.content_type or "application/octet-stream",
    )

    return {
        "job_id": result.id,
        "filename": file.filename,
        "content_type": file.content_type,
        "status": "queued",
    }


@router.get(
    "/debug/parse-preview/{job_id}",
    summary="parser preview 결과 조회",
    description="""
parse-preview로 시작한 preview 작업의 상태와 완료 결과를 조회합니다.

완료된 경우 parser 이름, node/chunk 수, 추출 텍스트 미리보기, 단계별 처리 시간 등이 포함될 수 있습니다.
""",
    response_description="preview 작업 상태와 parser 결과",
)
async def get_parse_preview(
    job_id: Annotated[str, Path(..., description="조회할 preview 작업 ID입니다.", examples=["task-id"])],
):
    status_info = get_task_status(job_id)
    progress = get_task_progress(job_id)
    if progress:
        status_info["progress"] = progress
    return status_info


def _manifest_item_to_file_entry(item: BatchManifestItem, *, source: str) -> dict:
    entry = {
        "object_key": item.object_key,
        "filename": item.filename,
        "content_type": item.content_type or "application/octet-stream",
        "source": source,
    }
    if item.checksum:
        entry["checksum"] = item.checksum
    if item.data_source_id:
        entry["data_source_id"] = item.data_source_id
    if item.data_source_type:
        entry["data_source_type"] = item.data_source_type
    if item.access_scope:
        entry["access_scope"] = item.access_scope
    if item.document_title:
        entry["document_title"] = item.document_title
    return entry


def _retryable_failed_file_entries(documents: list[dict], *, parent_job_id: str) -> list[dict]:
    entries = []
    for document in documents:
        if document.get("status") != "failed" or not document.get("object_key"):
            continue
        filename = document.get("filename") or _filename_from_object_key(document["object_key"])
        if not is_pdf_object_reference(filename=filename, object_key=document["object_key"]):
            continue
        entry = {
            "object_key": document["object_key"],
            "filename": filename,
            "content_type": document.get("content_type") or "application/octet-stream",
            "source": "retry_failed",
            "parent_job_id": parent_job_id,
        }
        if document.get("checksum"):
            entry["checksum"] = document["checksum"]
        if document.get("data_source_id"):
            entry["data_source_id"] = document["data_source_id"]
        if document.get("data_source_type"):
            entry["data_source_type"] = document["data_source_type"]
        if document.get("access_scope"):
            entry["access_scope"] = document["access_scope"]
        if document.get("document_title"):
            entry["document_title"] = document["document_title"]
        entries.append(entry)
    return entries


def _filename_from_object_key(object_key: str) -> str:
    return object_key.rstrip("/").rsplit("/", 1)[-1] or "unknown"
