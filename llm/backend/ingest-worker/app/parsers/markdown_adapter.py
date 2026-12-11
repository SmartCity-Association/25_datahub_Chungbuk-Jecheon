"""Markdown parser 출력을 기존 ParsedNode pipeline 형태로 변환합니다."""

from __future__ import annotations

import re
from html import unescape

from app.models.nodes import ParsedNode
from app.parsers.base_parser import ParsedDocument

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")
# [수정 이유 - A1] 브로슈어형 PDF의 원형 번호 아이콘(①②③...)이 pymupdf4llm에서
# 텍스트로는 그냥 "1" 같은 맨 숫자로 추출되는데, 그 아이콘의 폰트/이미지 크기가 커서
# 진짜 헤딩으로 오인식되는 경우가 실측으로 확인됨(test03.pdf 법주사 카드: "#### 1"
# 이라는 가짜 헤딩이 생겨 뒤따르는 노드들의 section_path가 [...,'1']로 오염되고,
# 정작 같은 카드의 "법주사 보은군 속리산면 법주사로 405"는 이 "1" 없이 다른
# section_path를 가져 서로 다른 섹션 취급을 받음). 진짜 헤딩이 숫자 1~2자로만
# 이루어지는 경우는 실질적으로 없다고 보고, 이런 "헤딩"은 구조 정보로 취급하지
# 않는다(section_path를 건드리지 않고 그냥 무시).
_NOISE_HEADING_RE = re.compile(r"^[0-9①-⑳]{1,2}$")
# [수정 이유 - A2] pdf_parser.py의 각 extractor(_extract_pymupdf4llm_document,
# _extract_docling_document, _build_pymupdf_document)는 페이지마다 "## Page N"
# 합성 헤딩을 끼워 넣는다. 이건 본문 헤딩과 markdown 레벨이 같은 2(##)라서 아래
# level 기반 section_path 절단 로직(section_path[:level-1])을 그대로 타면 index 0은
# 절대 안 잘려나가고(level-1=1), 문서 전체에서 "첫 페이지 라벨"이 영구히 고정된 채
# 이후 페이지들의 실제 라벨은 index 1에만 계속 덮어써진다(실측: test06.pdf 6페이지
# 본문인데 section_path=['Page 1', '충주호']로 나옴 — page_numbers=[6]과 모순).
# 페이지 전환은 항상 문서의 최상위 경계이므로, 이 마커를 만나면 markdown 레벨과
# 무관하게 section_path를 통째로 리셋한다.
_PAGE_MARKER_HEADING_RE = re.compile(r"^Page \d+$")


def convert_parsed_document_to_nodes(document: ParsedDocument) -> list[ParsedNode]:
    """Markdown ParsedDocument를 clean/tag/chunk 단계에서 쓰는 ParsedNode로 변환합니다."""

    nodes: list[ParsedNode] = []
    section_path: list[str] = []
    markdown_blocks = _split_markdown_blocks(document.content)
    page_numbers = _get_block_page_numbers(document, markdown_blocks)

    for block, page_number in zip(markdown_blocks, page_numbers, strict=True):
        heading = _HEADING_RE.match(block)
        if heading:
            title = _strip_markdown_inline(heading.group(2))
            # [수정 이유 - A1] 위 _NOISE_HEADING_RE 설명 참고. section_path를
            # 건드리지 않고 이 블록 자체를 건너뛴다 — 문서 구조가 아니라 장식용
            # 넘버링일 뿐이라 노드로 남길 정보도 없다.
            if _NOISE_HEADING_RE.match(title):
                continue
            level = len(heading.group(1))
            truncate_at = 0 if _PAGE_MARKER_HEADING_RE.match(title) else level - 1
            section_path = section_path[:truncate_at]
            section_path.append(title)
            nodes.append(
                ParsedNode(
                    text=title,
                    node_type="section",
                    section_path=section_path.copy(),
                    page_number=page_number,
                )
            )
            continue

        node_type = "table" if _is_markdown_table(block) else "paragraph"
        nodes.append(
            ParsedNode(
                text=block.strip(),
                node_type=node_type,
                section_path=section_path.copy(),
                page_number=page_number,
            )
        )

    return nodes


def _get_block_page_numbers(document: ParsedDocument, markdown_blocks: list[str]) -> list[int | None]:
    if not document.blocks:
        return [_get_metadata_page_number(document.metadata)] * len(markdown_blocks)

    # Keep the original renderer's headings, tables and lists verbatim. Align
    # their text against ordered source spans instead of rendering the IR twice.
    # A mismatch must not turn an uncertain location into a false citation.
    source_spans: list[tuple[int, int, int | None]] = []
    source_parts: list[str] = []
    offset = 0
    for block in document.blocks:
        part = _provenance_text(_source_block_text(block))
        if not part:
            continue
        source_parts.append(part)
        source_spans.append((offset, offset + len(part), _get_source_page_number(block)))
        offset += len(part)

    rendered_parts = [_provenance_text(block) for block in markdown_blocks]
    if "".join(source_parts) != "".join(rendered_parts):
        return [None] * len(markdown_blocks)

    pages: list[int | None] = []
    offset = 0
    span_index = 0
    for part in rendered_parts:
        end = offset + len(part)
        while span_index < len(source_spans) and source_spans[span_index][1] <= offset:
            span_index += 1
        overlapping_pages: set[int | None] = set()
        index = span_index
        while index < len(source_spans) and source_spans[index][0] < end:
            overlapping_pages.add(source_spans[index][2])
            index += 1
        pages.append(next(iter(overlapping_pages)) if len(overlapping_pages) == 1 else None)
        offset = end
    return pages


def _source_block_text(block: dict) -> str:
    table = block.get("table")
    if block.get("type") == "table" and isinstance(table, dict):
        cells = table.get("cells")
        if isinstance(cells, list):
            return " ".join(
                str(cell.get("text") or "")
                for row in cells
                if isinstance(row, list)
                for cell in row
                if isinstance(cell, dict)
            )
    text = str(block.get("text") or "")
    if block.get("type") == "image" and text:
        text = f"image {text}"
    if block.get("type") == "list":
        if block.get("listType") == "ordered" and not re.match(r"^\d+\.\s", text):
            text = f"1. {text}"
        children = block.get("children")
        if isinstance(children, list):
            text += " " + " ".join(_source_block_text(child) for child in children if isinstance(child, dict))
    if block.get("href"):
        text += str(block["href"])
    if block.get("footnoteText"):
        text += f" (주: {block['footnoteText']})"
    return text


def _provenance_text(text: str) -> str:
    text = re.sub(r"<br\s*/?>", " ", unescape(text), flags=re.IGNORECASE)
    return "".join(char for char in text if char.isalnum())


def _get_source_page_number(block: dict) -> int | None:
    page = block.get("pageNumber")
    if page is None and isinstance(block.get("bbox"), dict):
        page = block["bbox"].get("page")
    if type(page) is not int or page <= 0:
        return None
    # List text includes its descendants. A parent's page cannot stand in for
    # a child on another page or a child without independently known provenance.
    children = block.get("children")
    if isinstance(children, list) and any(
        not isinstance(child, dict) or _get_source_page_number(child) != page for child in children
    ):
        return None
    return page


def _split_markdown_blocks(markdown: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()
        if line.strip().startswith("```"):
            in_fence = not in_fence
            current.append(line)
            continue
        if not line.strip() and not in_fence:
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            continue
        current.append(line)

    if current:
        blocks.append("\n".join(current).strip())
    return [block for block in blocks if block]


def _is_markdown_table(block: str) -> bool:
    lines = [line for line in block.splitlines() if line.strip()]
    if len(lines) < 2:
        return False
    return "|" in lines[0] and bool(_TABLE_SEPARATOR_RE.match(lines[1]))


def _strip_markdown_inline(text: str) -> str:
    text = re.sub(r"[*_`]+", "", text)
    return text.strip()


def _get_metadata_page_number(metadata: dict) -> int | None:
    page_number = metadata.get("page_number")
    if isinstance(page_number, int):
        return page_number
    return None
