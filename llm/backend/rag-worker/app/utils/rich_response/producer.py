"""Rich Response V2 producer for rag-worker answers.

The chat-api owns final schema validation and fallback delivery. This
module keeps the worker side deterministic: the LLM writes the answer,
then this producer returns ``json`` / ``markdown`` only when a rich
renderer adds value. Plain text answers return ``None`` so chat-api can
keep the canonical message body without synthetic rich payloads.
"""

from __future__ import annotations

import re
from html import unescape
from typing import Any

_HTML_TAG_PATTERN = re.compile(r"</?[A-Za-z][^>]*>")
_HORIZONTAL_WHITESPACE_PATTERN = re.compile(r"[ \t\f\v]+")
_LIST_LINE_PATTERN = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?P<text>\S.*)$", re.MULTILINE)
_TOP_LEVEL_LIST_LINE_PATTERN = re.compile(r"^\s{0,3}(?:[-*+]|\d+[.)])\s+(?P<text>\S.*)$", re.MULTILINE)
_HEADING_PATTERN = re.compile(r"^\s{0,3}#{1,6}\s+(?P<text>\S.*)$", re.MULTILINE)
_TABLE_ROW_PATTERN = re.compile(r"^\s*\|.+\|\s*$", re.MULTILINE)
_TABLE_SEPARATOR_PATTERN = re.compile(
    r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$",
    re.MULTILINE,
)
_FENCED_CODE_PATTERN = re.compile(r"```|~~~")
_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_IMAGE_PATTERN = re.compile(r"!\[([^\]]*)\]\([^)]+\)")
_BOLD_PATTERN = re.compile(r"(\*\*|__)(.*?)\1")
_INLINE_CODE_PATTERN = re.compile(r"`([^`\n]+)`")
_SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?。！？])\s+")

_BUTTON_INTENT_KEYWORDS = ("버튼", "button", "선택지", "선택 버튼", "action")
_CARD_INTENT_KEYWORDS = ("카드", "card")
_RICH_JSON_INTENT_KEYWORDS = ("리치 응답", "rich response", "앱 ui", "ui", "json", "json 형태")


def build_rich_response(
    answer: str,
    *,
    question: str,
    follow_up_questions: list[str] | None = None,
    sources: list[dict] | None = None,
) -> dict[str, Any] | None:
    """Build a Rich Response V2 payload from a completed answer."""
    del sources

    content = _strip_html(answer).strip()
    if not content or not plain_text_fallback(content):
        return None

    json_response = _build_json_response(
        question=question,
        answer=content,
        follow_up_questions=follow_up_questions or [],
    )
    if json_response is not None:
        return json_response

    if looks_like_structured_markdown(content):
        return {
            "format": "markdown",
            "content": content,
        }
    return None


def looks_like_structured_markdown(text: str) -> bool:
    """Return true only for structural markdown, not inline styling."""
    if _TABLE_SEPARATOR_PATTERN.search(text) and len(_TABLE_ROW_PATTERN.findall(text)) >= 2:
        return True
    if _LIST_LINE_PATTERN.search(text):
        return True
    return bool(_FENCED_CODE_PATTERN.search(text))


def plain_text_fallback(text: str) -> str:
    """Convert markdown-ish answer text into plain text for internal extraction."""
    cleaned = _strip_html(text)
    cleaned = _IMAGE_PATTERN.sub(r"\1", cleaned)
    cleaned = _LINK_PATTERN.sub(r"\1", cleaned)
    cleaned = re.sub(r"^```.*$|^~~~.*$", "", cleaned, flags=re.MULTILINE)
    cleaned = _HEADING_PATTERN.sub(r"\g<text>", cleaned)
    cleaned = re.sub(r"^\s*>\s?", "", cleaned, flags=re.MULTILINE)
    cleaned = _LIST_LINE_PATTERN.sub(r"\g<text>", cleaned)
    cleaned = _INLINE_CODE_PATTERN.sub(r"\1", cleaned)
    cleaned = _BOLD_PATTERN.sub(r"\2", cleaned)

    lines: list[str] = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if not stripped:
            lines.append("")
            continue
        if _TABLE_SEPARATOR_PATTERN.fullmatch(stripped):
            continue
        if "|" in stripped:
            stripped = " ".join(part.strip() for part in stripped.strip("|").split("|") if part.strip())
        lines.append(_HORIZONTAL_WHITESPACE_PATTERN.sub(" ", stripped).strip())

    return _squash_blank_lines("\n".join(lines)).strip()


def _build_json_response(
    *,
    question: str,
    answer: str,
    follow_up_questions: list[str],
) -> dict[str, Any] | None:
    normalized_question = question.lower()
    blocks: list[dict[str, Any]] = []

    if _has_any(normalized_question, _CARD_INTENT_KEYWORDS):
        blocks = _build_card_blocks(answer)
    elif _has_any(normalized_question, _BUTTON_INTENT_KEYWORDS):
        blocks = _build_button_blocks(answer, follow_up_questions)
    elif _has_any(normalized_question, _RICH_JSON_INTENT_KEYWORDS):
        blocks = _build_button_blocks(answer, follow_up_questions)

    if not blocks:
        return None

    return {
        "format": "json",
        "content": {
            "type": "blocks",
            "blocks": blocks[:20],
        },
    }


def _build_button_blocks(answer: str, follow_up_questions: list[str]) -> list[dict[str, Any]]:
    action_texts = [_clean_inline_text(text) for text in follow_up_questions]
    if not action_texts:
        action_texts = _extract_top_level_list_items(answer, max_items=10)

    actions = [
        {"key": f"action-{index}", "text": _truncate(text, 200)}
        for index, text in enumerate(_unique_non_empty(action_texts), start=1)
    ]
    if not actions:
        return []

    return [
        {
            "type": "button",
            "key": "actions",
            "text": _truncate(_first_sentence(plain_text_fallback(answer)) or "원하는 항목을 선택해 주세요.", 1000),
            "actions": actions[:10],
        }
    ]


def _build_card_blocks(answer: str) -> list[dict[str, Any]]:
    heading_blocks = _card_blocks_from_headings(answer)
    if heading_blocks:
        return heading_blocks

    items = _extract_top_level_list_items(answer, max_items=20)
    blocks: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        title, description = _split_title_description(item)
        blocks.append(
            {
                "type": "card",
                "key": f"card-{index}",
                "text": _truncate(title, 2000),
                "description": _truncate(description, 2000) if description else None,
                "items": [],
            }
        )
    return blocks


def _card_blocks_from_headings(answer: str) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    current_title: str | None = None
    current_lines: list[str] = []

    for line in answer.splitlines():
        match = _HEADING_PATTERN.match(line)
        if match:
            _append_card_block(blocks, current_title, current_lines)
            current_title = _clean_inline_text(match.group("text"))
            current_lines = []
        elif current_title is not None:
            current_lines.append(line)

    _append_card_block(blocks, current_title, current_lines)
    return blocks


def _append_card_block(
    blocks: list[dict[str, Any]],
    title: str | None,
    lines: list[str],
) -> None:
    if not title:
        return

    items: list[dict[str, str]] = []
    description_lines: list[str] = []
    for line in lines:
        list_match = _LIST_LINE_PATTERN.match(line)
        if list_match:
            text = _clean_inline_text(list_match.group("text"))
            if text:
                items.append({"key": f"item-{len(items) + 1}", "text": _truncate(text, 500)})
        else:
            cleaned = _clean_inline_text(line)
            if cleaned:
                description_lines.append(cleaned)

    description = _truncate(" ".join(description_lines), 2000) if description_lines else None
    blocks.append(
        {
            "type": "card",
            "key": f"card-{len(blocks) + 1}",
            "text": _truncate(title, 2000),
            "description": description,
            "items": items[:20],
        }
    )


def _extract_top_level_list_items(text: str, *, max_items: int) -> list[str]:
    items = [_clean_inline_text(match.group("text")) for match in _TOP_LEVEL_LIST_LINE_PATTERN.finditer(text)]
    return _unique_non_empty(items)[:max_items]


def _split_title_description(text: str) -> tuple[str, str | None]:
    for separator in (":", "：", " - ", " – "):
        if separator in text:
            title, description = text.split(separator, 1)
            clean_title = _clean_inline_text(title)
            clean_description = _clean_inline_text(description)
            if clean_title and clean_description:
                return clean_title, clean_description
    return text, None


def _clean_inline_text(text: str) -> str:
    cleaned = plain_text_fallback(text).replace("\n", " ")
    return _HORIZONTAL_WHITESPACE_PATTERN.sub(" ", cleaned).strip()


def _first_sentence(text: str) -> str:
    compact = " ".join(line.strip() for line in text.splitlines() if line.strip())
    if not compact:
        return ""
    return _SENTENCE_SPLIT_PATTERN.split(compact, maxsplit=1)[0].strip()


def _strip_html(text: str) -> str:
    return _HTML_TAG_PATTERN.sub(" ", unescape(text.strip()))


def _squash_blank_lines(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text)


def _truncate(text: str, max_chars: int) -> str:
    return text[:max_chars].strip()


def _has_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _unique_non_empty(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        out.append(cleaned)
    return out
