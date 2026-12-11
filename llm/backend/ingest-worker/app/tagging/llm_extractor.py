"""Extract the department from document text using rules or the configured LLM."""

from __future__ import annotations

import logging

import httpx
from common.prompt_files import prompt_directory, read_prompt_file

from app.config import settings
from app.telemetry import telemetry

logger = logging.getLogger(__name__)

_DEPARTMENT_PATTERNS: dict[str, list[str]] = {
    "미래전략과": ["미래전략", "전략기획"],
    "일자리경제과": ["일자리", "경제", "산업육성", "연고산업", "기업지원"],
    "문화관광과": ["문화", "관광", "축제"],
    "복지정책과": ["복지", "사회보장"],
    "도시건설과": ["도시", "건설", "도로"],
    "환경과": ["환경", "폐기물", "수질"],
    "교육체육과": ["교육", "체육", "학교"],
    "보건소": ["보건", "의료", "방역", "건강"],
    "농업기술센터": ["농업", "농촌", "영농"],
    "스마트도시과": ["스마트시티", "스마트도시", "ICT"],
    "민원봉사과": ["민원", "봉사"],
    "세무과": ["세무", "세금", "지방세"],
    "재무과": ["재무", "예산", "결산", "보조금", "정산"],
    "총무과": ["총무", "인사", "조직"],
}


def extract_department(text: str) -> str | None:
    """Extract department name: rule-based first, LLM fallback."""
    dept = _rule_based_department(text)
    if dept:
        return dept

    if not settings.openai_llm_base_url:
        return None

    return _llm_extract_department(text)


def _rule_based_department(text: str) -> str | None:
    """Fast keyword matching against known department patterns."""
    for dept, keywords in _DEPARTMENT_PATTERNS.items():
        if any(kw in text for kw in keywords):
            return dept
    return None


def _llm_extract_department(text: str) -> str | None:
    """Call lightweight LLM to extract department from document text."""
    truncated = text[:2000]
    path = prompt_directory() / settings.tenant_id / "department.md"
    prompt = read_prompt_file(path).format(text=truncated)

    try:
        with telemetry.span(
            "ingest_worker.tagging.department_llm_extract",
            metadata={"input_length": len(truncated)},
        ):
            with httpx.Client(timeout=30) as client:
                response = client.post(
                    f"{settings.openai_llm_base_url.rstrip('/')}/completions",
                    json={
                        "prompt": prompt,
                        "max_tokens": 30,
                        "temperature": 0.0,
                    },
                )
                response.raise_for_status()
                result = response.json()
                answer = result.get("choices", [{}])[0].get("text", "").strip()
                if answer and answer.lower() != "unknown":
                    return answer.split("\n")[0].strip()
    except Exception:
        logger.debug("llm_department_extraction_failed", exc_info=True)

    return None
