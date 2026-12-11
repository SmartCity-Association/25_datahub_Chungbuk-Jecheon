"""ParsedNode 정리 및 클리닝 유틸리티"""

from __future__ import annotations

import re
import unicodedata

from app.models.nodes import ParsedNode

MIN_TEXT_LENGTH = 20
# [수정 이유 - B1] 브로슈어형 PDF(예: 관광지 소개 카드)를 docling 같은 레이아웃 기반 파서로 파싱하면
# "제목/주소" 헤딩 노드, "한 줄 태그라인" 문단 노드, "본문" 문단 노드가 각각 별도
# ParsedNode로 나뉘어 들어온다. chunk_nodes()는 노드 경계를 넘어 병합하지 않으므로,
# 그대로 두면 "법주사 보은군 속리산면 법주사로 405"(21자)나 "한국 국내 최대
# 메타세콰이어 숲"(17자) 같은 제목/태그라인이 본문과 분리된 채 이름 없는 단독
# 청크가 된다(실측: test03.pdf의 법주사·화인산림욕장 카드). MIN_TEXT_LENGTH(20)는
# 빈 텍스트/페이지 푸터 같은 진짜 쓰레기를 거르는 기준이라 이 목적엔 너무 낮아서,
# 별도로 더 큰 임계값을 둔다.
_SHORT_NODE_CHARS = 30


def clean_nodes(nodes: list[ParsedNode]) -> list[ParsedNode]:
    normalized: list[ParsedNode] = []
    for node in nodes:
        text = _normalize_text(node.text)
        if not text:
            continue
        # [수정 이유 - B1] 표 노드는 원래도 MIN_TEXT_LENGTH 미만이면 버려지던 대상이라
        # (구조화된 데이터를 텍스트 병합 대상으로 삼지 않기 위해) 이 판정만 여기서
        # 먼저 하고, 병합 대상에서는 아예 제외한다(_merge_short_nodes 참고).
        if node.node_type == "table" and len(text) < MIN_TEXT_LENGTH:
            continue
        normalized.append(_with_text(node, text))
    return _merge_short_nodes(normalized)


def _normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    text = re.sub(r"(?m)^\s*-+\s*\d+\s*-+\s*$", "", text).strip()
    text = re.sub(r"(?m)^\s*--\s*\d+\s+of\s+\d+\s*--\s*$", "", text, flags=re.IGNORECASE).strip()
    return text


def _with_text(node: ParsedNode, text: str) -> ParsedNode:
    return ParsedNode(
        text=text,
        node_type=node.node_type,
        page_number=node.page_number,
        section_path=node.section_path,
        table_id=node.table_id,
        table_columns=node.table_columns,
        row_start=node.row_start,
        row_end=node.row_end,
        parser_confidence=node.parser_confidence,
    )


def _merge_short_nodes(nodes: list[ParsedNode]) -> list[ParsedNode]:
    """[수정 이유 - B1] 짧은 노드(제목/주소/태그라인 등)를 버리지 않고 같은 섹션의
    다음 노드 앞에 이어붙인다.

    - section_path가 같은 경우에만 합친다 — 다른 섹션으로 새로 넘어간 노드까지
      끌어와 합치면 엉뚱한 내용이 섞인다.
    - 표 노드는 병합 대상/목적지 모두에서 제외한다 — 구조화된 데이터라 자유 텍스트
      병합과 맞지 않는다.
    - 병합할 곳이 없는 채로 남으면(섹션이 바뀌거나 문서 끝), 원래도 MIN_TEXT_LENGTH
      미만이던 조각은 기존 동작과 동일하게 버리고(tests/test_cleaning.py의
      test_removes_short_text가 이 동작을 검증함), 그보다 길지만 _SHORT_NODE_CHARS
      미만인 조각은 정보 손실을 막기 위해 단독 청크로라도 남긴다.
    """
    merged: list[ParsedNode] = []
    pending: ParsedNode | None = None
    for node in nodes:
        if pending is not None:
            if node.node_type != "table" and node.section_path == pending.section_path:
                node = _with_text(node, f"{pending.text}\n{node.text}".strip())
            elif len(pending.text) >= MIN_TEXT_LENGTH:
                merged.append(pending)
            pending = None
        if node.node_type != "table" and len(node.text) < _SHORT_NODE_CHARS:
            pending = node
            continue
        merged.append(node)
    if pending is not None and len(pending.text) >= MIN_TEXT_LENGTH:
        merged.append(pending)
    return merged
