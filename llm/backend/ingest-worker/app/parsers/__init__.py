"""파일 확장자별 parser dispatch와 ParsedDocument -> ParsedNode 변환 진입점."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.models.nodes import ParsedNode
from app.parsers.base_parser import BaseParser, ParsedDocument
from app.parsers.kordoc_parser import KordocParser
from app.parsers.markdown_adapter import convert_parsed_document_to_nodes

# PDF-only rollout: keep the text adapter available for a later re-enable.
# from app.parsers.text_parser import parse_text

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "UnsupportedDocumentTypeError",
    "validate_document_type",
    "BaseParser",  # 모든 parser가 맞춰야 하는 공통 인터페이스
    "KordocParser",  # kordoc Node package subprocess 실행 wrapper
    "ParsedDocument",  # parser 결과의 표준 표현
    "parse_document",  # 외부에서 쓰는 문서 파싱 진입점
    "parse_document_with_metadata",  # pipeline용 parser metadata 포함 파싱 진입점
]


# Shared ingestion policy. Legacy adapters remain in their own modules.
SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx"})


class UnsupportedDocumentTypeError(ValueError):
    """A disabled input format is permanent and must not be retried."""


def validate_document_type(file_path: Path | str) -> None:
    """Reject disabled formats before loading a parser or fetching its source."""
    if Path(file_path).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise UnsupportedDocumentTypeError(f"Unsupported file type: {file_path}. Only PDF and DOCX are enabled.")


def parse_document(file_path: Path) -> tuple[list[ParsedNode], str]:
    """문서 파일을 파싱하여 표준화된 노드 리스트로 반환하는 진입점입니다."""
    nodes, parser, _metadata = parse_document_with_metadata(file_path)
    return nodes, parser


def parse_document_with_metadata(file_path: Path) -> tuple[list[ParsedNode], str, dict]:
    """문서 파일을 파싱하고 parser metadata를 함께 반환합니다."""
    validate_document_type(file_path)
    if file_path.suffix.lower() == ".docx":
        from app.parsers.docx_parser import DocxParser

        document = _run_async(DocxParser().parse(file_path))
        return convert_parsed_document_to_nodes(document), _get_parser_name(document.metadata), document.metadata

    from app.parsers.pdf_parser import PdfParser

    document = _run_async(PdfParser().parse(file_path))
    return convert_parsed_document_to_nodes(document), _get_parser_name(document.metadata), document.metadata

    # Disabled for the PDF-only rollout, including deferred CSV/XLSX support.
    # Keep these dispatch branches to restore together with their dependencies.
    # ext = file_path.suffix.lower()
    # if ext == ".doc":
    #     from app.parsers.doc_parser import DocParser, convert_doc_to_nodes
    #
    #     document = _run_async(DocParser().parse(file_path))
    #     return convert_doc_to_nodes(document), _get_parser_name(document.metadata), document.metadata
    # if ext in {".hwp", ".hwpx", ".docx"}:
    #     document = _run_async(KordocParser().parse(file_path))
    #     return convert_parsed_document_to_nodes(document), _get_parser_name(document.metadata), document.metadata
    # if ext in {".csv", ".xls", ".xlsx"}:
    #     from app.parsers.tabular_parser import parse_tabular_with_metadata
    #
    #     nodes, metadata = parse_tabular_with_metadata(file_path)
    #     return nodes, "tabular", metadata
    # return parse_text(file_path), "plain-text", {"parser": "plain-text", "format": ext.lstrip(".")}


def _get_parser_name(metadata: dict) -> str:
    parser = metadata.get("parser")
    return parser if isinstance(parser, str) and parser else "unknown"


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError("Synchronous parser wrappers cannot run inside an active event loop")
