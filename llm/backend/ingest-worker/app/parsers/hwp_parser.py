"""HWP/HWPX를 Kordoc only로 처리하는 호환 wrapper."""

from __future__ import annotations

from pathlib import Path

from app.models.nodes import ParsedNode
from app.parsers.base_parser import BaseParser, ParsedDocument
from app.parsers.kordoc_parser import KordocParser
from app.parsers.markdown_adapter import convert_parsed_document_to_nodes
from app.parsers.pdf_parser import _run_async


class HwpParser(BaseParser):
    """fallback 없이 Kordoc에 위임하는 HWP/HWPX parser facade."""

    supported_extensions: set[str] = {".hwp", ".hwpx"}

    def __init__(self, *, kordoc_parser: KordocParser | None = None, **_ignored: object) -> None:
        self._kordoc_parser = kordoc_parser or KordocParser(supported_extensions=self.supported_extensions)

    async def parse(
        self,
        file_path: Path,
        artifacts_dir: Path | None = None,
    ) -> ParsedDocument:
        return await self._kordoc_parser.parse(file_path, artifacts_dir=artifacts_dir)


def parse_hwp(file_path: Path) -> list[ParsedNode]:
    """HWP/HWPX를 Kordoc으로 파싱하고 Markdown 결과를 node로 변환합니다."""
    return convert_parsed_document_to_nodes(_run_async(HwpParser().parse(file_path)))
