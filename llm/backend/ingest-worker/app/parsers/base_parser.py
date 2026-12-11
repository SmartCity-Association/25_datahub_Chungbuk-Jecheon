"""모든 파서의 기본 클래스와 공통 데이터 모델을 정의합니다."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, Field


class ParsedDocument(BaseModel):
    """파싱된 문서의 표준화된 표현입니다. 모든 파서 구현은 이 모델을 반환해야 합니다."""

    source_path: str
    content: str
    metadata: dict = Field(default_factory=dict)
    # Transient parser provenance; never copied into persisted parser_metadata.
    blocks: list[dict] = Field(default_factory=list)


class BaseParser(ABC):
    """파서 구현의 기본 클래스입니다. 파일 확장자에 따라 선택됩니다."""

    supported_extensions: set[str] = set()

    def supports(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.supported_extensions

    @abstractmethod
    async def parse(
        self,
        file_path: Path,
        artifacts_dir: Path | None = None,
    ) -> ParsedDocument:
        raise NotImplementedError
