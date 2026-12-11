from __future__ import annotations

import asyncio
import logging
import re
from pathlib import Path
from typing import Any

from app.config import settings
from app.models.nodes import ParsedNode
from app.parsers import UnsupportedDocumentTypeError
from app.parsers.base_parser import BaseParser, ParsedDocument
from app.parsers.kordoc_parser import KordocParser
from app.parsers.markdown_adapter import convert_parsed_document_to_nodes

logger = logging.getLogger(__name__)

_PDF_TEXT_EMPTY_ERROR = "PDF_TEXT_EXTRACTION_EMPTY"


class PdfParser(BaseParser):
    """Parse PDFs with docling first, then recover with Kordoc when docling errors out."""

    supported_extensions: set[str] = {".pdf"}

    def __init__(
        self,
        *,
        kordoc_parser: KordocParser | None = None,
        min_text_chars: int | None = None,
        **_ignored: object,
    ) -> None:
        self._kordoc_parser = kordoc_parser or KordocParser(supported_extensions=self.supported_extensions)
        self._min_text_chars = min_text_chars if min_text_chars is not None else settings.pdf_fallback_min_text_chars

    # Kordoc은 PDF 레이아웃/띄어쓰기 품질 문제로 기본 파서로는 쓰지 않지만, docling이
    # 예외로 실패했을 때의 최후 수단으로는 계속 사용한다 — 아래 parse() 참고.
    _USE_KORDOC = True

    # pymupdf4llm/plain pymupdf 폴백 경로는 더 이상 사용하지 않기로 해 비활성화함.
    # 관련 추출 함수(_extract_pymupdf_document, _extract_pymupdf4llm_document)와
    # 전용 헬퍼는 필요 시 되돌릴 수 있도록 지우지 않고 주석 처리만 해 남겨둔다.
    # _USE_PYMUPDF4LLM = False

    async def parse(
        self,
        file_path: Path,
        artifacts_dir: Path | None = None,
    ) -> ParsedDocument:
        ext = file_path.suffix.lower()
        if ext != ".pdf":
            raise ValueError(f"PdfParser supports only .pdf files: {ext}")

        try:
            return await asyncio.to_thread(
                _extract_docling_document,
                file_path,
                fallback_reason=None,
                min_text_chars=self._min_text_chars,
            )
        except UnsupportedDocumentTypeError:
            # 콘텐츠 타입 자체가 PDF가 아닌 영구적인 문제라 Kordoc으로도 복구되지 않는다.
            raise
        except Exception as exc:
            if not self._USE_KORDOC:
                raise
            logger.warning(
                "docling_failed_fallback_to_kordoc",
                extra={"document_filename": file_path.name, "error": _format_error(exc)},
            )
            document = await self._kordoc_parser.parse(file_path, artifacts_dir=artifacts_dir)
            document.metadata["fallback_from"] = "docling"
            document.metadata["fallback_reason"] = _format_error(exc)
            return document


def parse_pdf(file_path: Path) -> list[ParsedNode]:
    """Parse PDF with docling first, falling back to Kordoc on docling errors."""
    document = _run_async(PdfParser().parse(file_path))
    return convert_parsed_document_to_nodes(document)


def _format_error(exc: Exception) -> str:
    message = str(exc).strip() or exc.__class__.__name__
    return message[:500]


# pymupdf 폴백 경로(plain pymupdf text/words 모드) 비활성화. 사용하지 않기로 함 —
# 필요해지면 아래 주석만 해제하면 된다.
# def _extract_pymupdf_document(
#     file_path: Path,
#     *,
#     fallback_reason: str,
#     min_text_chars: int,
# ) -> ParsedDocument:
#     try:
#         import fitz  # type: ignore[import-not-found]
#     except ImportError as exc:
#         raise RuntimeError("PyMuPDF is required for PDF fallback parsing") from exc
# 
#     text_document = _build_pymupdf_document(
#         file_path,
#         fitz_module=fitz,
#         mode="text",
#         fallback_reason=fallback_reason,
#     )
#     text_length = _meaningful_text_length(text_document.content)
#     if text_length >= min_text_chars:
#         return text_document
# 
#     words_document = _build_pymupdf_document(
#         file_path,
#         fitz_module=fitz,
#         mode="words",
#         fallback_reason=fallback_reason,
#     )
#     words_length = _meaningful_text_length(words_document.content)
#     if words_length >= min_text_chars:
#         return words_document
# 
#     if _has_markdown_table(words_document.content):
#         return words_document
#     if words_length > 0:
#         return words_document
#     if text_length > 0:
#         return text_document
# 
#     raise RuntimeError(_PDF_TEXT_EMPTY_ERROR)
# 
# 
# def _extract_pymupdf4llm_document(
#     file_path: Path,
#     *,
#     fallback_reason: str,
#     min_text_chars: int,  # noqa: ARG001 - kept for signature parity with _extract_pymupdf_document
# ) -> ParsedDocument:
#     """레이아웃 인식 마크다운 추출 (컬럼/라벨 뒤섞임, 표 중복 문제 해결).
# 
#     plain pymupdf 텍스트 모드는 컬럼 순서를 무시하고(세로 위치만 봄), 표 영역을
#     본문 줄글에서 제외하지 않아 표 내용이 중복된다. 두 문제 다 pymupdf4llm의
#     레이아웃 분석 엔진으로 해결됨을 실제 문서로 확인했다:
#     app/parsers/pdf_pymupdf_layout_improvement.md, pdf_table_duplication_issue.md 참고.
#     """
#     try:
#         import fitz  # type: ignore[import-not-found]
#         import pymupdf4llm
#     except ImportError as exc:
#         raise RuntimeError("pymupdf4llm is required for layout-aware PDF parsing") from exc
# 
#     doc = fitz.open(file_path)
#     try:
#         # MuPDF도 확장자와 무관하게 EPUB/XPS 등을 내용 기반으로 열 수 있다 —
#         # _build_pymupdf_document와 동일한 방어 로직.
#         if not doc.is_pdf:
#             raise UnsupportedDocumentTypeError("PDF_CONTENT_TYPE_INVALID: source is not a PDF document")
#         page_count = getattr(doc, "page_count", None) or len(doc)
#     finally:
#         doc.close()
# 
#     # use_ocr=True(기본값)는 tesseract 설치를 요구한다 — 이미지 기반 PDF는
#     # 기존과 동일하게 텍스트 없음으로 처리되어 아래 empty-text 가드에서 걸러진다.
#     pages = pymupdf4llm.to_markdown(str(file_path), page_chunks=True, use_ocr=False)
# 
#     parts: list[str] = []
#     blocks: list[dict[str, Any]] = []
#     for index, page in enumerate(pages, start=1):
#         page_number = page.get("metadata", {}).get("page_number") or index
#         text = _normalize_pymupdf4llm_text(str(page.get("text") or ""))
#         if not text:
#             continue
#         parts.append(f"## Page {page_number}\n\n{text}")
#         blocks.append({"type": "heading", "text": f"Page {page_number}", "pageNumber": page_number})
#         blocks.append({"type": "paragraph", "text": text, "pageNumber": page_number})
# 
#     content = "\n\n".join(parts).strip()
#     if _meaningful_text_length(content) == 0:
#         raise RuntimeError(_PDF_TEXT_EMPTY_ERROR)
# 
#     metadata = {
#         "parser": "pymupdf4llm",
#         "selected_path": "pymupdf4llm",
#         "fallback_from": "kordoc",
#         "fallback_reason": fallback_reason,
#         "format": "pdf",
#         "source_ext": ".pdf",
#         "page_count": page_count,
#         "pymupdf4llm_table_count": content.count("\n| ---") + content.count("\n|---"),
#     }
#     return ParsedDocument(source_path=str(file_path), content=content, metadata=metadata, blocks=blocks)


_docling_converter: Any | None = None


def _build_docling_converter() -> Any:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    # OCR은 꺼둔다 — 과거 docling 도입 때 OCR 활성 상태로 실측 peak RSS가 1.7G까지
    # 치솟아 메모리 한도를 1G->4G로 올려야 했고, 결국 그 부담 때문에 kordoc/pymupdf로
    # 전환하며 제거된 이력이 있다(RL-25, 커밋 5216766/8e5b61d 참고). 텍스트 레이어가
    # 없는 이미지 기반 PDF는 기존과 동일하게 PDF_TEXT_EXTRACTION_EMPTY로 처리된다.
    pipeline_options = PdfPipelineOptions(do_ocr=False)
    pipeline_options.table_structure_options.mode = TableFormerMode.ACCURATE
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)})


def _get_docling_converter() -> Any:
    # Celery의 prefork 워커 풀에서는 자식 프로세스마다 별도의 모듈 상태를 가지므로
    # 프로세스당 한 번만 모델을 로드해 재사용한다(문서마다 새로 만들면 페이지당
    # 수십 초의 모델 로딩 비용이 매 문서마다 반복됨).
    global _docling_converter
    if _docling_converter is None:
        _docling_converter = _build_docling_converter()
    return _docling_converter


def _extract_docling_document(
    file_path: Path,
    *,
    fallback_reason: str | None,
    min_text_chars: int,  # noqa: ARG001 - kept for signature parity with sibling extractors
) -> ParsedDocument:
    # pymupdf(fitz)로 실제 콘텐츠가 PDF인지 한 번 더 검증하던 확장자-무관 방어 로직은
    # 주석 처리함 — 확장자 검증(validate_document_type/PdfParser.parse())만으로 충분하다고
    # 판단. 필요해지면 아래를 되돌릴 것:
    #
    # try:
    #     import fitz  # type: ignore[import-not-found]
    # except ImportError as exc:
    #     raise RuntimeError("PyMuPDF is required for PDF content-type validation") from exc
    #
    # probe_doc = fitz.open(file_path)
    # try:
    #     if not probe_doc.is_pdf:
    #         raise UnsupportedDocumentTypeError("PDF_CONTENT_TYPE_INVALID: source is not a PDF document")
    # finally:
    #     probe_doc.close()

    try:
        converter = _get_docling_converter()
    except ImportError as exc:
        raise RuntimeError("docling is required for docling PDF parsing") from exc

    result = converter.convert(str(file_path))
    document = result.document

    parts: list[str] = []
    blocks: list[dict[str, Any]] = []
    for page_number in sorted(document.pages):
        # escape_html/escape_underscores 기본값(True)은 렌더링용 markdown을 염두에 둔 것이라
        # "&", "_"가 있는 텍스트가 "&amp;", "\_"로 바뀌어 그대로 청크/임베딩에 남는다(실측:
        # test03.pdf "정지용생가&정지용문학관"이 "정지용생가&amp;정지용문학관"으로 노출됨).
        # 이 markdown을 렌더링하는 곳은 없고 원문 텍스트로만 쓰이므로 이스케이프를 끈다.
        text = _normalize_text(
            document.export_to_markdown(
                page_no=page_number,
                image_placeholder="",
                escape_html=False,
                escape_underscores=False,
            )
        )
        if not text:
            continue
        parts.append(f"## Page {page_number}\n\n{text}")
        blocks.append({"type": "heading", "text": f"Page {page_number}", "pageNumber": page_number})
        blocks.append({"type": "paragraph", "text": text, "pageNumber": page_number})

    content = "\n\n".join(parts).strip()
    if _meaningful_text_length(content) == 0:
        raise RuntimeError(_PDF_TEXT_EMPTY_ERROR)

    metadata = {
        "parser": "docling",
        "selected_path": "docling",
        "fallback_reason": fallback_reason,
        "format": "pdf",
        "source_ext": ".pdf",
        "page_count": document.num_pages(),
        "docling_table_count": len(document.tables),
    }
    return ParsedDocument(source_path=str(file_path), content=content, metadata=metadata, blocks=blocks)


# [수정 이유 - D1] <u>/~~ 외에 **bold**, <sup>/<sub>, 그림 캡션 HTML 주석도 그대로
# 두면 임베딩되는 텍스트에 그대로 남는 게 실측으로 확인됨:
#   - "영<sup>동</sup>" 처럼 <sup> 태그가 글자 사이에 끼어 section_title/본문에
#     그대로 노출됨 (test03.pdf "영동" 페이지 제목)
#   - "**남부권관광협의회**" 처럼 굵게 표시된 부분에 "**"가 그대로 남아 임베딩됨
#   - "<!-- Start of picture text -->...<!-- End of picture text -->" 주석
#     마커 자체가 문자 그대로 청크 본문에 섞여 나옴 (그림에서 추출한 텍스트임을
#     표시하는 마커일 뿐인데, 마커 문자열 자체는 의미 없는 노이즈)
# <u>/<sup>/<sub>처럼 내용은 남기고 태그만 지워야 하는 것과, **처럼 좌우 마커만
# 지우면 되는 것, 그림 캡션 주석처럼 마커만 지우고 안의 텍스트는 살리는 것 모두
# "태그/마커만 제거, 감싸인 텍스트는 보존"이라는 동일한 원칙으로 처리한다.
# _PYMUPDF4LLM_DECORATION_RE = re.compile(
#     r"</?u>|</?sup>|</?sub>|~~|\*\*|<!--\s*(?:Start|End) of picture text\s*-->"
# )
# 
# 
# def _normalize_pymupdf4llm_text(value: str) -> str:
#     """<u>밑줄</u>, ~~취소선~~, **굵게**, <sup>/<sub>, 그림 캡션 HTML 주석 등
#     인라인 서식 마커를 제거한다 (감싸인 텍스트 자체는 보존).
# 
#     이런 마커가 마침표 바로 앞/뒤에 붙는 경우(예: "~~.~~")가 있어서, 그대로 두면
#     semantic_kure._split_sentences()의 마침표 기반 문장 분할이 깨진다.
#     """
#     return _normalize_text(_PYMUPDF4LLM_DECORATION_RE.sub("", value))


# def _build_pymupdf_document(
#     file_path: Path,
#     *,
#     fitz_module: Any,
#     mode: str,
#     fallback_reason: str,
# ) -> ParsedDocument:
#     doc = fitz_module.open(file_path)
#     parts: list[str] = []
#     blocks: list[dict[str, Any]] = []
#     table_count = 0
#     try:
#         # MuPDF also opens EPUB/XPS and other formats by content, even when the
#         # filename ends in .pdf. Do not re-enable them through PDF fallback.
#         if not doc.is_pdf:
#             raise UnsupportedDocumentTypeError("PDF_CONTENT_TYPE_INVALID: source is not a PDF document")
#         page_count = getattr(doc, "page_count", None)
#         if page_count is None:
#             page_count = len(doc)
#         for page_index, page in enumerate(doc, start=1):
#             text = _extract_page_text(page, mode=mode)
#             tables = _extract_page_tables(page)
#             table_count += len(tables)
# 
#             page_parts: list[str] = []
#             page_blocks: list[dict[str, Any]] = [
#                 {"type": "heading", "text": f"Page {page_index}", "pageNumber": page_index}
#             ]
#             if text:
#                 page_parts.append(text)
#                 page_blocks.append({"type": "paragraph", "text": text, "pageNumber": page_index})
#             page_parts.extend(tables)
#             page_blocks.extend({"type": "paragraph", "text": table, "pageNumber": page_index} for table in tables)
#             if page_parts:
#                 parts.append(f"## Page {page_index}\n\n" + "\n\n".join(page_parts))
#                 blocks.extend(page_blocks)
#     finally:
#         close = getattr(doc, "close", None)
#         if callable(close):
#             close()
# 
#     content = "\n\n".join(parts).strip()
#     metadata = {
#         "parser": "pymupdf",
#         "selected_path": f"pymupdf_{mode}",
#         "fallback_from": "kordoc",
#         "fallback_reason": fallback_reason,
#         "format": "pdf",
#         "source_ext": ".pdf",
#         "page_count": page_count,
#         "pymupdf_table_count": table_count,
#     }
#     return ParsedDocument(source_path=str(file_path), content=content, metadata=metadata, blocks=blocks)
# 
# 
# def _extract_page_text(page: Any, *, mode: str) -> str:
#     if mode == "text":
#         return _normalize_text(str(page.get_text("text") or ""))
#     if mode == "words":
#         return _rebuild_words_text(page.get_text("words") or [])
#     raise ValueError(f"Unsupported PyMuPDF extraction mode: {mode}")
# 
# 
# def _extract_page_tables(page: Any) -> list[str]:
#     find_tables = getattr(page, "find_tables", None)
#     if not callable(find_tables):
#         return []
#     try:
#         tables = find_tables()
#     except Exception:
#         return []
# 
#     table_items = getattr(tables, "tables", tables)
#     try:
#         table_iter = iter(table_items or [])
#     except TypeError:
#         return []
# 
#     markdown_tables: list[str] = []
#     for table in table_iter:
#         try:
#             markdown = _table_to_markdown(table.extract())
#         except Exception:
#             continue
#         if markdown:
#             markdown_tables.append(markdown)
#     return markdown_tables
# 
# 
# def _rebuild_words_text(words: list[Any]) -> str:
#     if not words:
#         return ""
#     rows: dict[tuple[int, int], list[Any]] = {}
#     row_order: dict[tuple[int, int], tuple[float, int, int]] = {}
#     for word in words:
#         if len(word) < 8:
#             continue
#         block_no = int(word[5])
#         line_no = int(word[6])
#         key = (block_no, line_no)
#         rows.setdefault(key, []).append(word)
#         row_order[key] = (float(word[1]), block_no, line_no)
# 
#     lines: list[str] = []
#     for key in sorted(rows, key=lambda item: row_order[item]):
#         line_words = sorted(rows[key], key=lambda item: float(item[0]))
#         line = " ".join(str(word[4]).strip() for word in line_words if str(word[4]).strip())
#         if line:
#             lines.append(line)
#     return _normalize_text("\n".join(lines))
# 
# 
# def _table_to_markdown(rows: list[list[Any]] | None) -> str:
#     cleaned = _trim_table(rows or [])
#     if not cleaned:
#         return ""
# 
#     width = max(len(row) for row in cleaned)
#     normalized_rows = [_pad_row(row, width) for row in cleaned]
#     header = normalized_rows[0]
#     body = normalized_rows[1:]
#     if not any(cell.strip() for cell in header) and body:
#         header = [f"Column {index}" for index in range(1, width + 1)]
# 
#     lines = [_markdown_row(header), _markdown_row(["---"] * width)]
#     lines.extend(_markdown_row(row) for row in body)
#     return "\n".join(lines)
# 
# 
# def _trim_table(rows: list[list[Any]]) -> list[list[str]]:
#     cleaned_rows = [[_normalize_table_cell(cell) for cell in row] for row in rows]
#     cleaned_rows = [row for row in cleaned_rows if any(cell for cell in row)]
#     if not cleaned_rows:
#         return []
# 
#     width = max(len(row) for row in cleaned_rows)
#     padded = [_pad_row(row, width) for row in cleaned_rows]
#     keep_columns = [index for index in range(width) if any(row[index] for row in padded)]
#     if not keep_columns:
#         return []
#     return [[row[index] for index in keep_columns] for row in padded]
# 
# 
# def _normalize_table_cell(value: Any) -> str:
#     if value is None:
#         return ""
#     return _escape_markdown_cell(_normalize_text(str(value)).replace("\n", "<br>"))
# 
# 
# def _pad_row(row: list[str], width: int) -> list[str]:
#     return row + [""] * (width - len(row))
# 
# 
# def _markdown_row(row: list[str]) -> str:
#     return "| " + " | ".join(row) + " |"
# 
# 
# def _escape_markdown_cell(value: str) -> str:
#     return value.replace("|", "\\|")


def _normalize_text(value: str) -> str:
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = "\n".join(line.rstrip() for line in value.split("\n"))
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _meaningful_text_length(value: str) -> int:
    return len(re.sub(r"\s+", "", value or ""))


# def _has_markdown_table(value: str) -> bool:
#     return "\n| ---" in value or "\n|---" in value


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError("Synchronous parser wrappers cannot run inside an active event loop")
