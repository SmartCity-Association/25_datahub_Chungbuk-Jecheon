from __future__ import annotations

from pathlib import Path

from app.models.nodes import ParsedNode
from app.parsers.base_parser import BaseParser, ParsedDocument
from app.parsers.kordoc_parser import KordocParser
from app.parsers.markdown_adapter import convert_parsed_document_to_nodes
from app.parsers.pdf_parser import _run_async


class DocxParser(BaseParser):
    """Compatibility facade for the v1 Kordoc-only DOCX parser path."""

    supported_extensions: set[str] = {".docx"}

    def __init__(self, *, kordoc_parser: KordocParser | None = None, **_ignored: object) -> None:
        self._kordoc_parser = kordoc_parser or KordocParser(supported_extensions=self.supported_extensions)

    async def parse(
        self,
        file_path: Path,
        artifacts_dir: Path | None = None,
    ) -> ParsedDocument:
        ext = file_path.suffix.lower()
        if ext != ".docx":
            raise ValueError(f"DocxParser supports only .docx files: {ext}")
        return await self._kordoc_parser.parse(file_path, artifacts_dir=artifacts_dir)


def parse_docx(file_path: Path) -> list[ParsedNode]:
    document = _run_async(DocxParser().parse(file_path))
    return convert_parsed_document_to_nodes(document)
