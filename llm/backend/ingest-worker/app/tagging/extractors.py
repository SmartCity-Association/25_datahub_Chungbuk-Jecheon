"""Rule-based metadata extractors for year, date, business name, etc."""

from __future__ import annotations

import re


def extract_year(*values: str) -> int | None:
    for value in values:
        match = re.search(r"(20\d{2})\s*년?", value)
        if match:
            return int(match.group(1))
        short = re.search(r"[''](\d{2})\.", value)
        if short:
            return 2000 + int(short.group(1))
    return None


def extract_date(text: str) -> str | None:
    match = re.search(r"(20\d{2})[.\-년]\s*(\d{1,2})[.\-월]\s*(\d{1,2})", text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    return f"{year:04d}-{month:02d}-{day:02d}"


def extract_business_name(title: str, text: str) -> str | None:
    haystack = title + "\n" + text
    explicit = re.search(r"공\s*고\s*명\s*:\s*([^\n]{2,80})", text)
    if explicit:
        return " ".join(explicit.group(1).split())
    title_match = re.search(r"20\d{2}년\s+([가-힣A-Za-z0-9·\-\s]{2,50}사업)", title)
    if title_match:
        return " ".join(title_match.group(1).split())
    generic = re.search(r"([가-힣A-Za-z0-9·\-\s]{2,40}(?:사업|프로그램))", haystack)
    if generic:
        return " ".join(generic.group(1).split())
    return None


def first_match(patterns: list[str], text: str) -> str | None:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return None
