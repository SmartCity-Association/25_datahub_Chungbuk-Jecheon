from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from common.privacy import PrivateRequest
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_INLINE_HTML_PATTERN = re.compile(r"</?[A-Za-z][^>]*>")

RICH_RESPONSE_JSON_EXAMPLE = {
    "format": "json",
    "content": {
        "type": "blocks",
        "blocks": [
            {
                "type": "card",
                "key": "youth-rent-support",
                "text": "청년 월세 지원",
                "description": "월 최대 20만원까지 지원합니다.",
                "items": [
                    {
                        "key": "target",
                        "text": "만 19세부터 34세 이하 청년",
                    },
                ],
            },
            {
                "type": "button",
                "key": "youth-rent-actions",
                "text": "원하는 작업을 선택하세요.",
                "actions": [
                    {
                        "key": "ask-youth-rent-apply",
                        "text": "신청 방법 보기",
                    },
                ],
            },
        ],
    },
}

RICH_RESPONSE_MARKDOWN_EXAMPLE = {
    "format": "markdown",
    "content": "| 항목 | 내용 |\n| --- | --- |\n| 지원금 | 월 최대 20만원 |",
}

SELECTED_ACTION_EXAMPLE = {
    "key": "ask-youth-rent-apply",
    "text": "신청 방법 보기",
}

MESSAGE_RESPONSE_EXAMPLE = {
    "id": "11111111-1111-1111-1111-111111111111",
    "session_id": "22222222-2222-2222-2222-222222222222",
    "role": "assistant",
    "content": "청년 월세 지원은 월 최대 20만원까지 지원합니다.",
    "rich_response": RICH_RESPONSE_JSON_EXAMPLE,
    "sources": [],
    "follow_up_questions": [],
    "metadata": None,
    "created_at": "2026-04-27T09:00:00Z",
}

MESSAGE_LIST_RESPONSE_EXAMPLE = {
    "conversation_id": "22222222-2222-2222-2222-222222222222",
    "messages": [MESSAGE_RESPONSE_EXAMPLE],
    "total": 1,
    "page": 1,
    "size": 20,
    "has_next": False,
}

SSE_RICH_RESPONSE_EXAMPLE = (
    "id: 1714123456789-0\n"
    'data: {"type":"rich_response","data":{"format":"json",'
    '"content":{"type":"blocks","blocks":[{"type":"card","key":"youth-rent-support",'
    '"text":"청년 월세 지원","description":"월 최대 20만원까지 지원합니다.",'
    '"items":[{"key":"target","text":"만 19세부터 34세 이하 청년"}]},'
    '{"type":"button","key":"youth-rent-actions","text":"원하는 작업을 선택하세요.",'
    '"actions":[{"key":"ask-youth-rent-apply","text":"신청 방법 보기"}]}]}}}\n\n'
    "event: done\n"
    'data: {"type":"done","data":null}\n\n'
)


def _reject_inline_html(value: str | None) -> str | None:
    if value is not None and _INLINE_HTML_PATTERN.search(value):
        raise ValueError("rich response does not allow inline HTML")
    return value


class Role(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class RichResponseFormat(StrEnum):
    JSON = "json"
    MARKDOWN = "markdown"
    TEXT = "text"


class RichResponseAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # action 기본 계약은 key/text다. payload/value는 V2 초기 응답에서 제외한다.
    key: str = Field(..., min_length=1, max_length=100, description="FE가 서버로 다시 전달할 action 식별자")
    text: str = Field(..., min_length=1, max_length=200, description="사용자에게 보여줄 action 문구")

    _validate_text_has_no_inline_html = field_validator("text")(_reject_inline_html)


class RichResponseItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(..., min_length=1, max_length=100, description="list/card item 식별자")
    text: str = Field(..., min_length=1, max_length=500, description="사용자에게 보여줄 item 문구")

    _validate_text_has_no_inline_html = field_validator("text")(_reject_inline_html)


class RichResponseButtonBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["button"] = Field(description="버튼 묶음 block")
    key: str = Field(..., min_length=1, max_length=100, description="block 식별자")
    text: str = Field(..., min_length=1, max_length=1000, description="버튼 위에 표시할 안내 문구")
    actions: list[RichResponseAction] = Field(..., min_length=1, max_length=10, description="버튼 action 목록")

    _validate_text_has_no_inline_html = field_validator("text")(_reject_inline_html)


class RichResponseListBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["list"] = Field(description="목록 block")
    key: str = Field(..., min_length=1, max_length=100, description="block 식별자")
    text: str = Field(..., min_length=1, max_length=1000, description="목록 제목 또는 안내 문구")
    items: list[RichResponseItem] = Field(..., min_length=1, max_length=50, description="목록 item")

    _validate_text_has_no_inline_html = field_validator("text")(_reject_inline_html)


class RichResponseCardBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["card"] = Field(description="카드 block")
    key: str = Field(..., min_length=1, max_length=100, description="block 식별자")
    text: str = Field(..., min_length=1, max_length=2000, description="카드 제목")
    description: str | None = Field(default=None, min_length=1, max_length=2000, description="카드 설명")
    items: list[RichResponseItem] = Field(default_factory=list, max_length=20, description="카드 부가 정보")

    _validate_text_has_no_inline_html = field_validator("text", "description")(_reject_inline_html)


RichResponseJsonBlock = Annotated[
    RichResponseButtonBlock | RichResponseListBlock | RichResponseCardBlock,
    Field(discriminator="type"),
]


class RichResponseBlocksContent(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                RICH_RESPONSE_JSON_EXAMPLE["content"],
            ],
        },
    )

    type: Literal["blocks"] = Field(default="blocks", description="구조화 UI block payload")
    blocks: list[RichResponseJsonBlock] = Field(..., min_length=1, max_length=20, description="렌더링할 block 목록")


class SelectedAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(..., min_length=1, max_length=100, description="사용자가 선택한 action 식별자")
    text: str = Field(..., min_length=1, max_length=200, description="사용자가 선택한 action 문구")

    _validate_text_has_no_inline_html = field_validator("text")(_reject_inline_html)


class SourceInfo(BaseModel):
    chunk_id: UUID | str = ""
    # upstream source에 따라 rag-worker가 빈 문자열이나 UUID가 아닌 식별자를
    # 보낼 수 있으므로 두 형태를 모두 허용한다. UUID만 받도록 좁히는 작업은
    # admin-api ingest facade가 UUID 보장을 제공한 뒤 별도 단계에서 진행한다.
    document_id: UUID | str = ""
    document_title: str = ""
    page_number: int | None = None
    chunk_content: str = ""
    highlighted_content: str | None = None
    similarity_score: float = 0.0
    source_url: str | None = None
    section_title: str | None = None
    is_table: bool = False
    keywords: list[str] = Field(default_factory=list)


class MessageMetadata(BaseModel):
    processing_time_ms: int | None = None
    tokens_used: int | None = None
    model_version: str | None = None
    confidence_score: float | None = None
    langfuse_trace_id: str | None = None
    tenant_id: str | None = None
    intent_type: str | None = None
    retrieval_executed: bool | None = None
    retrieval_empty: bool | None = None
    hit_count: int | None = None
    source_count: int | None = None
    selected_action: SelectedAction | None = None
    # 스트리밍 워커가 "done" 전에 "error" 이벤트를 보낸 경우 채워진다.
    # assistant row에 그대로 보존해서 UI가 왜 답변 본문이 비었는지
    # 표시할 수 있게 한다. (Plan 005 D-3)
    error: str | None = None


class RichResponse(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={
            "examples": [
                RICH_RESPONSE_JSON_EXAMPLE,
                RICH_RESPONSE_MARKDOWN_EXAMPLE,
            ],
        },
    )

    format: RichResponseFormat = Field(default=RichResponseFormat.TEXT, description="FE 렌더 방식")
    content: str | RichResponseBlocksContent = Field(description="format별 실제 렌더 데이터")

    @model_validator(mode="after")
    def validate_content_matches_format(self) -> RichResponse:
        if self.format == RichResponseFormat.JSON:
            if not isinstance(self.content, RichResponseBlocksContent):
                raise ValueError("format=json rich response content must be a blocks object")
        elif not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("format=markdown/text rich response content must be a non-empty string")
        else:
            _reject_inline_html(self.content)
        return self


class AttachedFileInfo(BaseModel):
    file_id: str
    name: str
    size: int | None = None
    file_type: str | None = None


class MessageCreate(PrivateRequest):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "content": "청년 월세 지원 신청 방법 알려줘",
                    "stream": False,
                },
                {
                    "content": "신청 방법 보기",
                    "stream": True,
                    "selected_action": SELECTED_ACTION_EXAMPLE,
                },
            ],
        },
    )

    content: str = Field(..., min_length=1, max_length=10000, description="사용자 질문 또는 선택한 action 문구")
    stream: bool = Field(default=True, description="SSE 스트리밍 응답 여부")
    is_rag: bool = Field(
        default=False,
        description="true이면 기존 RAG/NL2SQL 의도 분류와 오케스트레이션을 사용하고, "
        "false이면 검색·SQL 조회 없이 일반 질의응답을 수행한다. 생략하면 false.",
    )
    selected_menu: str | None = Field(
        default=None,
        max_length=200,
        description="화면의 선택 메뉴. 생략할 수 있고, 보내면 오케스트레이션에 그대로 전달된다.",
    )
    selected_area_name: str | None = Field(
        default=None,
        max_length=200,
        description="화면의 선택 읍/면/동/시 이름. 생략할 수 있고, 보내면 오케스트레이션에 그대로 전달된다.",
    )
    selected_action: SelectedAction | None = Field(
        default=None,
        description="버튼 클릭처럼 FE가 선택한 rich response action. RAG 질문 본문은 content를 사용한다.",
    )
    files: list[AttachedFileInfo] | None = Field(default=None)


class MessageResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        json_schema_extra={
            "examples": [
                MESSAGE_RESPONSE_EXAMPLE,
            ],
        },
    )

    id: UUID
    session_id: UUID
    role: Role
    content: str
    rich_response: RichResponse | None = None
    sources: list[SourceInfo] = []
    follow_up_questions: list[str] = []
    metadata: MessageMetadata | None = Field(
        None,
        validation_alias="response_metadata",
    )
    # Plan 019 (B-4): worker-owned persistence surface. ``run_id`` is
    # the per-execution UUID minted by chat-api; ``status`` is the
    # terminal outcome the worker recorded (``completed`` | ``failed``).
    # ``error_code`` / ``error_stage`` give the UI a coarse failure
    # signal so it can render "retry" affordances. Legacy rows and user
    # messages keep these ``None``. New sync-path assistant messages fill
    # ``run_id``/``status`` for trace correlation; streaming rows use the
    # same id as the worker persistence idempotency key.
    run_id: UUID | None = None
    status: str | None = None
    error_code: str | None = None
    error_stage: str | None = None
    created_at: datetime
    files: list[AttachedFileInfo] | None = None


class MessageListResponse(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                MESSAGE_LIST_RESPONSE_EXAMPLE,
            ],
        },
    )

    conversation_id: UUID
    messages: list[MessageResponse]
    total: int
    page: int
    size: int
    has_next: bool


class StreamChunk(BaseModel):
    """SSE 스트리밍 응답의 개별 청크"""

    type: str = Field(
        description="token | sources | follow_up | rich_response | metadata | done | error",
    )
    data: dict | str | list | None = None
