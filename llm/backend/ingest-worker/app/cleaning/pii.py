"""색인 전 ParsedNode의 개인정보 마스킹.

텍스트 추출과 정리(clean_nodes) 이후, 태깅·청킹·임베딩 이전에 적용한다. 노드는
이미 페이지 번호를 가지고 있어서 파서별 출처 정렬(content ↔ blocks)에 영향을 주지
않는다. 규칙은 답변 출력 단계와 같은 ``common.pii.mask_pii`` 전체를 그대로 쓴다.

RustFS에 저장되는 원본 파일과 다운로드는 마스킹하지 않는다. 마스킹 대상은 검색용
색인(청크·임베딩·페이로드)뿐이다.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import replace

from common.pii import mask_pii

from app.models.nodes import ParsedNode


def mask_nodes(nodes: list[ParsedNode]) -> tuple[list[ParsedNode], Counter[str]]:
    """노드 본문·섹션 경로·표 컬럼명을 마스킹해 새 노드 목록과 카테고리별 건수를 반환한다.

    건수에는 카테고리 이름만 담는다. 마스킹 전 원문은 로그·텔레메트리로 새지 않도록
    반환하지 않는다.
    """
    counts: Counter[str] = Counter()

    def _mask(text: str) -> str:
        masked, findings = mask_pii(text)
        counts.update(finding.category for finding in findings)
        return masked

    masked_nodes = [
        replace(
            node,
            text=_mask(node.text),
            section_path=[_mask(part) for part in node.section_path],
            table_columns=[_mask(column) for column in node.table_columns],
        )
        for node in nodes
    ]
    return masked_nodes, counts
