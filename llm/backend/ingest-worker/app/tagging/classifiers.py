"""Rule-based document type and business domain classifiers."""

from __future__ import annotations


def infer_document_type(title: str, text: str) -> str | None:
    candidates = {
        "공고문": ["모집공고", "공고"],
        "사업 지침서": ["사업 지침", "시행지침"],
        "운영 매뉴얼": ["운영 매뉴얼", "매뉴얼"],
        "정산 지침": ["정산", "집행 승인"],
        "FAQ": ["FAQ", "Q&A", "질의응답"],
    }
    haystack = title + "\n" + text
    for doc_type, keywords in candidates.items():
        if any(keyword in haystack for keyword in keywords):
            return doc_type
    return None


def infer_business_domain(title: str, text: str) -> str | None:
    haystack = title + "\n" + text
    if "시군구연고산업" in haystack:
        return "시군구연고산업육성"
    if "스마트시티" in haystack:
        return "스마트시티"
    if "민원" in haystack:
        return "민원"
    return None
