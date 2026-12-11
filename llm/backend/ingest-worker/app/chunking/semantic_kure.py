"""KURE embedding similarity based semantic splitter."""

from __future__ import annotations

import math
import re
from collections.abc import Callable

EmbeddingFn = Callable[[list[str]], list[list[float]]]


class SemanticChunkingError(RuntimeError):
    """Raised when semantic boundary detection cannot complete."""


def split_semantic_kure(
    text: str,
    *,
    max_size: int,
    threshold: float,
    embedder: EmbeddingFn | None = None,
    min_size: int = 0,
) -> list[str]:
    """Split text on embedding-similarity topic boundaries.

    Short or single-sentence text still goes through this semantic module, but
    it can naturally return one chunk without calling the embedding endpoint.

    min_size는 유사도 임계값(threshold)보다 우선하는 하한선이다 — 누적된 현재 청크가
    아직 min_size에 못 미치면, 다음 문장과의 유사도가 threshold 밑으로 떨어져도 끊지
    않고 계속 이어붙인다. max_size는 여전히 무조건적인 상한으로 우선 적용된다.
    """
    stripped = text.strip()
    if not stripped:
        return []

    sentences = _split_sentences(stripped)
    if len(sentences) <= 1:
        return _size_guard(sentences or [stripped], max_size=max_size)

    embed = embedder or _embed_texts
    try:
        embeddings = embed(sentences)
    except Exception as exc:  # noqa: BLE001
        raise SemanticChunkingError(str(exc) or exc.__class__.__name__) from exc
    if len(embeddings) != len(sentences):
        raise SemanticChunkingError(f"Embedding count mismatch: got {len(embeddings)}, expected {len(sentences)}")

    chunks: list[str] = []
    current: list[str] = [sentences[0]]
    for index, sentence in enumerate(sentences[1:], start=1):
        similarity = _cosine_similarity(embeddings[index - 1], embeddings[index])
        candidate = " ".join([*current, sentence]).strip()
        current_length = len(" ".join(current).strip())
        should_break = len(candidate) > max_size or (
            similarity < threshold and current_length >= min_size
        )
        if should_break and current:
            chunks.extend(_size_guard(current, max_size=max_size))
            current = [sentence]
        else:
            current.append(sentence)

    if current:
        chunks.extend(_size_guard(current, max_size=max_size))
    return [chunk for chunk in chunks if chunk]


def _embed_texts(texts: list[str]) -> list[list[float]]:
    from app.indexing.embedder import embed_texts

    return embed_texts(texts)


# [수정 이유 - C1] "가./나./다." 같은 목록 라벨이 본문과 분리되어 무의미한 1~4자
# 청크로 고립되는 버그 때문에 추가. 실제 test01.pdf(제안요청서형 문서)를 pymupdf4llm
# 으로 파싱했을 때 "- 가.", "- 나.", "- 다", "- 라." ... 처럼 라벨 10개가 전부 단독
# 청크가 되고, 그 뒤를 잇는 본문("본사업은 계약일부터...")도 라벨 없이 따로 떨어져
# 나오는 게 확인됨(총 962개 청크 중 168개가 20자 미만 SHORT). 원인은 아래
# _SENTENCE_END_RE가 "~다."류 문장 종결 어미와 "다."(가나다 순서의 라벨)를 구분하지
# 못해서, "다."만 있는 줄을 그 자체로 완결된 "문장"으로 잘라버리기 때문.
# 상세 분석은 semantic_kure_list_boundary_issue.md 참고.
_LIST_MARKER_RE = re.compile(r"\n(?=\s*(?:[-*]\s*)?(?:[○●•]|\d+\.|[가-힣]\.)\s)")
_SENTENCE_END_RE = re.compile(r"(?<=[.!?。！？])\s+|(?<=[다요죠함음됨임])\.\s*")
_SHORT_SENTENCE_CHARS = 10


def _split_sentences(text: str) -> list[str]:
    """텍스트를 문장 단위로 분할한다.

    [수정 이유 - C1] 두 단계로 나눠서 목록 라벨 고립을 막는다:
    1) _LIST_MARKER_RE로 "줄바꿈 + 목록 마커(○/숫자./가-힣+마침표, 앞에 markdown
       bullet "- "가 붙어도 인식)" 지점을 먼저 강제로 분리한다. 이렇게 하면
       "○ 서비스 4." 같은 라벨이 절대 앞 문단 끝에 붙어서 나오지 않고, 항상 다음
       항목의 시작으로 인식된다.
    2) 그래도 "가.", "다"처럼 라벨 하나만 남는 짧은 조각은 _merge_short_sentences로
       뒤따르는 문장에 이어붙인다.
    """
    sentences: list[str] = []
    for segment in _LIST_MARKER_RE.split(text):
        normalized = re.sub(r"\s+", " ", segment).strip()
        if not normalized:
            continue
        sentences.extend(part.strip() for part in _SENTENCE_END_RE.split(normalized) if part.strip())
    return _merge_short_sentences(sentences)


def _merge_short_sentences(sentences: list[str]) -> list[str]:
    """[수정 이유 - C1] _LIST_MARKER_RE로도 못 막는 라벨 고립 케이스를 처리한다.

    "다."는 정규식상 "~다."류 문장 종결 어미와 구분이 안 돼 _LIST_MARKER_RE 이후에도
    독립된 문장으로 남는다("- 다"). 라벨 종류(가./나./○.../숫자.)를 패턴으로 일일이
    구분하려 하면 "○ 서비스 3." 같은 복합 라벨에서 놓치는 경우가 실측으로 확인되어,
    대신 "짧으면 무조건 다음 문장에 합친다"는 단순한 길이 기준을 쓴다 — 실제 데이터로
    검증했을 때 이 방식이 라벨 종류를 가리지 않고 두 케이스를 모두 해결했다.
    """
    merged: list[str] = []
    pending = ""
    for sentence in sentences:
        if pending:
            sentence = f"{pending} {sentence}".strip()
            pending = ""
        if len(sentence) <= _SHORT_SENTENCE_CHARS:
            pending = sentence
            continue
        merged.append(sentence)
    if pending:
        merged.append(pending)
    return merged


def _size_guard(sentences: list[str], *, max_size: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > max_size:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(_hard_wrap(sentence, max_size=max_size))
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_size:
            current = candidate
        else:
            chunks.append(current.strip())
            current = sentence
    if current:
        chunks.append(current.strip())
    return chunks


def _hard_wrap(text: str, *, max_size: int) -> list[str]:
    chunks: list[str] = []
    for index in range(0, len(text), max_size):
        chunk = text[index : index + max_size].strip()
        if chunk:
            chunks.append(chunk)
    return chunks


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise SemanticChunkingError(f"Embedding dimension mismatch: {len(left)} != {len(right)}")
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        raise SemanticChunkingError("Zero-norm embedding vector")
    return dot / (left_norm * right_norm)
