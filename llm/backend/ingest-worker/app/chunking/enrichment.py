"""Chunk-level metadata enrichment — section title, article number, keywords."""

from __future__ import annotations

import re


def detect_section_title(text: str) -> str | None:
    first_line = text.splitlines()[0].strip() if text.splitlines() else ""
    if re.match(r"^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]\.?\s+", first_line):
        return first_line
    roman_multiline = re.search(r"(?m)^([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])\s*$\n\s*([^\n]{2,40})", text[:200])
    if roman_multiline:
        return f"{roman_multiline.group(1)} {roman_multiline.group(2).strip()}"
    if re.match(r"^\d+[.)]\s+", first_line):
        return first_line
    return None


def detect_article_number(text: str) -> str | None:
    match = re.search(r"제\s*\d+\s*조(?:의\s*\d+)?", text)
    return match.group(0).replace(" ", "") if match else None


def extract_keywords(text: str, *, limit: int = 8) -> list[str]:
    candidates = re.findall(r"[가-힣A-Za-z0-9][가-힣A-Za-z0-9·_\-]{2,}", text)
    stopwords = {"그리고", "또는", "대한", "있습니다", "합니다", "사업", "지원"}
    keywords: list[str] = []
    for token in candidates:
        if token in stopwords or token in keywords:
            continue
        keywords.append(token)
        if len(keywords) >= limit:
            break
    return keywords
