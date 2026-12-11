from __future__ import annotations

import re
from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

FONT_NAME = "NotoSansKR"
FONT_BOLD_NAME = "NotoSansKR-Bold"
FONT_PATH = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "NotoSansKR-Regular.ttf"

PAGE_MARGIN_X = 42
PAGE_MARGIN_TOP = 46
PAGE_MARGIN_BOTTOM = 42
CONTENT_WIDTH = A4[0] - (PAGE_MARGIN_X * 2)

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
UNORDERED_RE = re.compile(r"^\s*[-*]\s+(.+)$")
ORDERED_RE = re.compile(r"^\s*\d+[.)]\s+(.+)$")
QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
ROLE_RE = re.compile(r"^\[(user|assistant|system)\s+@ .+\]$", re.IGNORECASE)
INLINE_RE = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)]+)\)")
METADATA_PREFIXES = ("Conversation ID:", "Created:", "Exported:", "Messages:")


def render_text_export_pdf(text: str, *, title: str | None = None) -> bytes:
    """Render a text/markdown conversation export as an embedded-font PDF."""
    _ensure_korean_font_registered()

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=PAGE_MARGIN_X,
        rightMargin=PAGE_MARGIN_X,
        topMargin=PAGE_MARGIN_TOP,
        bottomMargin=PAGE_MARGIN_BOTTOM,
        title=title or "conversation export",
        author="chat-api",
    )

    story = _build_markdown_story(text)
    if not story:
        story = [Paragraph("(empty conversation)", _styles()["body"])]

    document.build(story)
    return buffer.getvalue()


def _ensure_korean_font_registered() -> None:
    if not FONT_PATH.exists():
        raise RuntimeError(f"PDF font file not found: {FONT_PATH}")

    try:
        pdfmetrics.getFont(FONT_NAME)
    except KeyError:
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(FONT_PATH)))

    try:
        pdfmetrics.getFont(FONT_BOLD_NAME)
    except KeyError:
        pdfmetrics.registerFont(TTFont(FONT_BOLD_NAME, str(FONT_PATH)))

    pdfmetrics.registerFontFamily(
        FONT_NAME,
        normal=FONT_NAME,
        bold=FONT_BOLD_NAME,
        italic=FONT_NAME,
        boldItalic=FONT_BOLD_NAME,
    )


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle(
        "base",
        fontName=FONT_NAME,
        fontSize=10,
        leading=15,
        textColor=colors.HexColor("#1f2937"),
        spaceAfter=6,
    )
    return {
        "title": ParagraphStyle(
            "title",
            parent=base,
            fontName=FONT_BOLD_NAME,
            fontSize=17,
            leading=23,
            textColor=colors.HexColor("#111827"),
            spaceAfter=12,
        ),
        "heading2": ParagraphStyle(
            "heading2",
            parent=base,
            fontName=FONT_BOLD_NAME,
            fontSize=13,
            leading=18,
            textColor=colors.HexColor("#111827"),
            spaceBefore=8,
            spaceAfter=7,
        ),
        "heading3": ParagraphStyle(
            "heading3",
            parent=base,
            fontName=FONT_BOLD_NAME,
            fontSize=11.5,
            leading=16,
            textColor=colors.HexColor("#111827"),
            spaceBefore=6,
            spaceAfter=5,
        ),
        "meta": ParagraphStyle(
            "meta",
            parent=base,
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#6b7280"),
            spaceAfter=2,
        ),
        "role": ParagraphStyle(
            "role",
            parent=base,
            fontName=FONT_BOLD_NAME,
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#374151"),
            spaceBefore=8,
            spaceAfter=5,
        ),
        "body": base,
        "quote": ParagraphStyle(
            "quote",
            parent=base,
            leftIndent=12,
            spaceBefore=6,
            spaceAfter=8,
            borderPadding=(4, 0, 4, 8),
            borderWidth=0.5,
            borderColor=colors.HexColor("#d1d5db"),
            textColor=colors.HexColor("#4b5563"),
            backColor=colors.HexColor("#f9fafb"),
        ),
        "code": ParagraphStyle(
            "code",
            parent=base,
            fontSize=8.5,
            leading=12,
            leftIndent=4,
            rightIndent=4,
            spaceBefore=4,
            spaceAfter=8,
            borderPadding=7,
            borderWidth=0.5,
            borderColor=colors.HexColor("#d1d5db"),
            backColor=colors.HexColor("#f3f4f6"),
            textColor=colors.HexColor("#111827"),
        ),
        "list": ParagraphStyle(
            "list",
            parent=base,
            leftIndent=4,
            spaceAfter=3,
        ),
        "table_header": ParagraphStyle(
            "table_header",
            parent=base,
            fontName=FONT_BOLD_NAME,
            fontSize=8.2,
            leading=11,
            wordWrap="CJK",
            textColor=colors.HexColor("#111827"),
        ),
        "table_cell": ParagraphStyle(
            "table_cell",
            parent=base,
            fontSize=8,
            leading=10.5,
            wordWrap="CJK",
            textColor=colors.HexColor("#374151"),
        ),
    }


def _build_markdown_story(text: str) -> list:
    styles = _styles()
    story: list = []
    lines = text.splitlines()
    index = 0

    while index < len(lines):
        raw = lines[index]
        stripped = raw.strip()

        if not stripped:
            story.append(Spacer(1, 4))
            index += 1
            continue

        if stripped.startswith("```"):
            code_lines: list[str] = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith("```"):
                code_lines.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            story.append(_code_block(code_lines, styles["code"]))
            continue

        if _is_rule(stripped):
            story.append(
                HRFlowable(
                    width="100%",
                    thickness=0.6,
                    color=colors.HexColor("#d1d5db"),
                    spaceBefore=8,
                    spaceAfter=8,
                ),
            )
            index += 1
            continue

        heading = HEADING_RE.match(stripped)
        if heading:
            index += 1
            level = len(heading.group(1))
            content = heading.group(2).strip()
            if content.startswith(METADATA_PREFIXES):
                story.append(Paragraph(_inline_markup(content), styles["meta"]))
            elif level == 1:
                story.append(Paragraph(_inline_markup(content), styles["title"]))
            elif level == 2:
                story.append(Paragraph(_inline_markup(content), styles["heading2"]))
            else:
                story.append(Paragraph(_inline_markup(content), styles["heading3"]))
            continue

        if ROLE_RE.match(stripped):
            story.append(Paragraph(_inline_markup(stripped), styles["role"]))
            index += 1
            continue

        if UNORDERED_RE.match(raw):
            items, index = _consume_list(lines, index, UNORDERED_RE, styles["list"])
            story.append(_list_flowable(items, ordered=False))
            continue

        if ORDERED_RE.match(raw):
            items, index = _consume_list(lines, index, ORDERED_RE, styles["list"])
            story.append(_list_flowable(items, ordered=True))
            continue

        if QUOTE_RE.match(raw):
            quote_lines: list[str] = []
            while index < len(lines):
                quote_match = QUOTE_RE.match(lines[index])
                if not quote_match:
                    break
                quote_lines.append(quote_match.group(1).strip())
                index += 1
            story.append(Paragraph(_inline_markup(" ".join(quote_lines)), styles["quote"]))
            continue

        if _is_table_start(lines, index):
            table, index = _consume_table(lines, index, styles)
            story.append(table)
            continue

        paragraph_lines: list[str] = []
        while index < len(lines) and not _is_block_start_at(lines, index):
            paragraph_lines.append(lines[index].strip())
            index += 1
        paragraph = " ".join(line for line in paragraph_lines if line)
        if paragraph:
            story.append(Paragraph(_inline_markup(paragraph), styles["body"]))

    return story


def _consume_list(
    lines: list[str],
    start: int,
    pattern: re.Pattern[str],
    style: ParagraphStyle,
) -> tuple[list[ListItem], int]:
    items: list[ListItem] = []
    index = start
    while index < len(lines):
        match = pattern.match(lines[index])
        if not match:
            break
        items.append(ListItem(Paragraph(_inline_markup(match.group(1).strip()), style)))
        index += 1
    return items, index


def _list_flowable(items: list[ListItem], *, ordered: bool) -> ListFlowable:
    return ListFlowable(
        items,
        bulletType="1" if ordered else "bullet",
        bulletFontName=FONT_NAME,
        bulletFontSize=9,
        leftIndent=18,
        bulletOffsetY=1,
        spaceBefore=2,
        spaceAfter=6,
    )


def _code_block(lines: list[str], style: ParagraphStyle) -> Paragraph:
    escaped_lines = [escape(line.expandtabs(4), quote=False) or "&nbsp;" for line in lines]
    return Paragraph("<br/>".join(escaped_lines), style)


def _consume_table(lines: list[str], start: int, styles: dict[str, ParagraphStyle]) -> tuple[Table, int]:
    header = _split_table_row(lines[start])
    separator = _split_table_row(lines[start + 1])
    alignments = _table_alignments(separator)
    column_count = len(header)

    rows: list[list[str]] = []
    index = start + 2
    while index < len(lines):
        stripped = lines[index].strip()
        if not stripped or "|" not in stripped or _is_table_separator(_split_table_row(stripped)):
            break
        rows.append(_normalize_table_row(_split_table_row(stripped), column_count))
        index += 1

    normalized_header = _normalize_table_row(header, column_count)
    data = [
        [Paragraph(_inline_markup(cell), styles["table_header"]) for cell in normalized_header],
        *[[Paragraph(_inline_markup(cell), styles["table_cell"]) for cell in row] for row in rows],
    ]
    table = Table(
        data,
        colWidths=_table_col_widths([normalized_header, *rows]),
        hAlign="LEFT",
        repeatRows=1,
        splitByRow=1,
        spaceBefore=6,
        spaceAfter=10,
    )
    table_style_commands: list[tuple] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d1d5db")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#9ca3af")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for column, alignment in enumerate(alignments[:column_count]):
        table_style_commands.append(("ALIGN", (column, 1), (column, -1), alignment))
    table.setStyle(TableStyle(table_style_commands))
    return table, index


def _is_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines) or "|" not in lines[index]:
        return False
    header = _split_table_row(lines[index])
    separator = _split_table_row(lines[index + 1])
    return len(header) >= 2 and len(separator) >= len(header) and _is_table_separator(separator)


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]

    cells: list[str] = []
    current: list[str] = []
    escaped = False
    for char in stripped:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "|":
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    cells.append("".join(current).strip())
    return cells


def _is_table_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def _table_alignments(separator: list[str]) -> list[str]:
    alignments: list[str] = []
    for cell in separator:
        stripped = cell.strip()
        if stripped.startswith(":") and stripped.endswith(":"):
            alignments.append("CENTER")
        elif stripped.endswith(":"):
            alignments.append("RIGHT")
        else:
            alignments.append("LEFT")
    return alignments


def _normalize_table_row(cells: list[str], column_count: int) -> list[str]:
    if len(cells) < column_count:
        return [*cells, *([""] * (column_count - len(cells)))]
    return cells[:column_count]


def _table_col_widths(rows: list[list[str]]) -> list[float]:
    column_count = max((len(row) for row in rows), default=1)
    if column_count <= 0:
        return [CONTENT_WIDTH]

    weights: list[int] = []
    for column in range(column_count):
        longest = max((_display_len(row[column]) for row in rows if column < len(row)), default=4)
        weights.append(max(4, min(longest, 24)))

    total_weight = sum(weights) or column_count
    return [CONTENT_WIDTH * (weight / total_weight) for weight in weights]


def _display_len(text: str) -> int:
    return sum(2 if ord(char) > 127 else 1 for char in text)


def _is_block_start_at(lines: list[str], index: int) -> bool:
    return _is_table_start(lines, index) or _is_block_start(lines[index])


def _is_block_start(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return True
    return (
        stripped.startswith("```")
        or _is_rule(stripped)
        or HEADING_RE.match(stripped) is not None
        or ROLE_RE.match(stripped) is not None
        or UNORDERED_RE.match(line) is not None
        or ORDERED_RE.match(line) is not None
        or QUOTE_RE.match(line) is not None
    )


def _is_rule(stripped: str) -> bool:
    return len(stripped) >= 3 and set(stripped) <= {"-", "=", "\u2500"}


def _inline_markup(text: str) -> str:
    parts: list[str] = []
    cursor = 0
    for match in INLINE_RE.finditer(text):
        parts.append(escape(text[cursor : match.start()], quote=False))
        code, bold, link_text, link_url = match.groups()
        if code is not None:
            parts.append(f'<font name="{FONT_NAME}" color="#111827">{escape(code, quote=False)}</font>')
        elif bold is not None:
            parts.append(f"<b>{escape(bold, quote=False)}</b>")
        else:
            label = escape(link_text or "", quote=False)
            url = escape(link_url or "", quote=False)
            parts.append(f"<u>{label}</u> ({url})")
        cursor = match.end()
    parts.append(escape(text[cursor:], quote=False))
    return "".join(parts)
