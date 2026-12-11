"""Chunking — split parsed nodes into indexed chunks with metadata enrichment.

RL-121 default path:
  - table nodes use the table-preserving splitter
  - all non-table nodes use KURE semantic splitting
  - semantic failures fall back to recursive, then fixed, in the same collection
"""

from __future__ import annotations

import re
from dataclasses import replace

from app.chunking.enrichment import detect_article_number, detect_section_title, extract_keywords
from app.chunking.fixed import split_fixed
from app.chunking.options import ChunkingOptions
from app.chunking.recursive import split_recursive
from app.chunking.semantic_kure import EmbeddingFn, SemanticChunkingError, split_semantic_kure
from app.chunking.strategies import TableSplitPart, split_table_with_metadata
from app.config import settings
from app.models.chunks import ChunkRecord
from app.models.metadata import DocumentMetadata
from app.models.nodes import ParsedNode
from app.utils import stable_chunk_id

TABLE_STRATEGY = "table-splitter-v1"


def chunk_nodes(
    *,
    metadata: DocumentMetadata,
    nodes: list[ParsedNode],
    chunk_size: int,
    chunk_overlap: int,
    semantic_embedder: EmbeddingFn | None = None,
    merge_paragraphs: bool = True,
) -> list[ChunkRecord]:
    options = _default_options()
    chunks: list[ChunkRecord] = []
    # merge_paragraphs=True(기본값)면 같은 섹션 아래 짧은 형제 노드들을 분할 전에
    # 하나로 합친다 — 자세한 내용은 _merge_paragraph_nodes 참고.
    # merge_paragraphs=False면 기존 방식(노드 1개 = 그룹 1개)을 그대로 쓰고, 각
    # 노드는 자기 자신의 페이지 번호 하나만 갖는다. test_chunk_pipeline.py의
    # --compare-merge가 병합 전/후를 비교하기 위해 이 옵션을 사용한다.
    groups = (
        _merge_paragraph_nodes(nodes, max_size=chunk_size)
        if merge_paragraphs
        else [
            ([node.page_number] if node.page_number is not None else [], node)
            for node in nodes
        ]
    )
    # page_numbers는 node에서 바로 꺼내지 않고 그룹에서 받아온다 — 병합된 노드는
    # 더 이상 페이지 번호가 하나가 아니라 여러 노드의 페이지 합집합이기 때문.
    for page_numbers, node in groups:
        split_result = _split_node(
            node,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            options=options,
            semantic_embedder=semantic_embedder,
        )
        for part in split_result.parts:
            content = part.text if isinstance(part, TableSplitPart) else part
            section_title = node.section_path[-1] if node.section_path else detect_section_title(content)
            article_number = detect_article_number(content)
            chunk_index = len(chunks)
            chunk_id = stable_chunk_id(metadata.document_id, chunk_index, content)
            is_table = node.node_type == "table"
            has_nums = is_table and _has_numbers(content)
            semantic_threshold = None
            if split_result.applied_strategy != TABLE_STRATEGY:
                semantic_threshold = options.semantic_threshold
            chunks.append(
                ChunkRecord(
                    chunk_id=chunk_id,
                    document_id=metadata.document_id,
                    document_title=metadata.document_title,
                    chunk_index=chunk_index,
                    content=content,
                    source_type=metadata.source_type,
                    page_numbers=page_numbers,
                    section_title=section_title,
                    section_path=node.section_path,
                    article_number=article_number,
                    is_table=is_table,
                    keywords=extract_keywords(content),
                    access_scope=metadata.access_scope,
                    is_conversation=metadata.is_conversation,
                    conversation_id=metadata.conversation_id,
                    data_source_type=metadata.data_source_type,
                    structure_type=_infer_structure_type(node, article_number),
                    has_numerical_data=has_nums,
                    table_id=node.table_id,
                    table_columns=node.table_columns,
                    row_start=part.row_start if isinstance(part, TableSplitPart) else node.row_start,
                    row_end=part.row_end if isinstance(part, TableSplitPart) else node.row_end,
                    chunk_strategy=options.chunk_strategy,
                    chunk_strategy_version=options.chunk_strategy_version,
                    semantic_threshold=semantic_threshold,
                    applied_strategy=split_result.applied_strategy,
                    fallback_reason=split_result.fallback_reason,
                    fallback_collection=split_result.fallback_collection,
                    target_collection=split_result.target_collection,
                )
            )
    return chunks


class _SplitResult:
    def __init__(
        self,
        *,
        parts: list[str | TableSplitPart],
        applied_strategy: str,
        fallback_reason: str | None = None,
        fallback_collection: str | None = None,
        target_collection: str | None = None,
    ) -> None:
        self.parts = parts
        self.applied_strategy = applied_strategy
        self.fallback_reason = fallback_reason
        self.fallback_collection = fallback_collection
        self.target_collection = target_collection


class _FallbackResult:
    def __init__(self, *, parts: list[str], strategy: str, diagnostics: list[str]) -> None:
        self.parts = parts
        self.strategy = strategy
        self.diagnostics = diagnostics


def _split_node(
    node: ParsedNode,
    *,
    chunk_size: int,
    chunk_overlap: int,
    options: ChunkingOptions,
    semantic_embedder: EmbeddingFn | None,
) -> _SplitResult:
    """Route table nodes to table splitter and all other nodes to semantic KURE."""
    if node.node_type == "table":
        return _SplitResult(
            parts=split_table_with_metadata(
                node.text,
                size=settings.table_chunk_size,
                max_rows=settings.table_chunk_max_rows,
                overlap_rows=settings.table_chunk_overlap_rows,
                row_start=node.row_start,
            ),
            applied_strategy=TABLE_STRATEGY,
        )

    try:
        return _SplitResult(
            parts=split_semantic_kure(
                node.text,
                max_size=chunk_size,
                threshold=options.semantic_threshold,
                embedder=semantic_embedder,
                min_size=options.semantic_min_chunk_size,
            ),
            applied_strategy=options.chunk_strategy,
        )
    except SemanticChunkingError as exc:
        if not settings.semantic_chunking_fallback_enabled:
            raise
        fallback = _split_legacy_fallback_chain(
            node.text,
            size=chunk_size,
            overlap=chunk_overlap,
        )
        fallback_reason = str(exc)
        if fallback.diagnostics:
            fallback_reason = f"{fallback_reason}; " + "; ".join(fallback.diagnostics)
        return _SplitResult(
            parts=fallback.parts,
            applied_strategy=f"fallback-{fallback.strategy}",
            fallback_reason=fallback_reason,
        )


def _merge_paragraph_nodes(
    nodes: list[ParsedNode], *, max_size: int
) -> list[tuple[list[int], ParsedNode]]:
    """같은 section_path를 공유하는 연속된 비-테이블 노드들을 하나의 노드로 합친다.

    docling 같은 레이아웃 기반 파서는 브로슈어형 PDF에서 화면상의 줄/캡션 하나하나를 별개의
    짧은 노드로 뽑아낸다. 이걸 노드 단위로 그대로 쪼개면, 여러 개를 합쳐도 여전히
    chunk_size 안에 여유 있게 들어가는데도, 그리고 그 형제 노드들이 뒤에서는 다시
    등장하지 않는 섹션 제목을 공유하고 있는데도, 각각이 문맥 없는 초소형 청크가
    되어버린다. 먼저 합친 뒤 split_semantic_kure에 넘기면, 원래 문단 경계를 넘나들며
    의미 유사도 기반 분할이 제대로 동작해서 실제 주제가 바뀌는 지점에서만 쪼개지고,
    섹션 제목 텍스트(그 자체도 노드다)가 뒤따르는 본문과 한 청크에 남게 된다.

    합쳐진 그룹의 page_numbers는 원본 노드들의 페이지 번호를 정렬한 합집합이다.
    합쳐진 뒤에도 추가로 더 쪼개지면, 그렇게 나온 모든 청크가 이 합집합을 그대로
    물려받는다(문장 단위로 정확히 어느 페이지에서 왔는지는 알 수 없으므로 감수하는
    근사치다) — 섹션이 페이지 경계를 넘어갈 때만 영향이 있다.
    """
    groups: list[tuple[list[int], ParsedNode]] = []
    buffer: list[ParsedNode] = []  # 현재 병합 중인 노드들

    def flush() -> None:
        """buffer에 쌓인 노드들을 하나의 그룹으로 확정해서 groups에 추가한다."""
        if not buffer:
            return
        if len(buffer) == 1:
            # 병합 대상이 없었던 단일 노드 — 기존 동작과 동일하게 그대로 사용.
            single = buffer[0]
            pages = [single.page_number] if single.page_number is not None else []
            groups.append((pages, single))
        else:
            # 텍스트는 줄바꿈으로 이어붙이고, section_path/node_type 등 나머지
            # 메타데이터는 첫 번째 노드 것을 기준으로 삼는다(dataclasses.replace).
            # node_type은 "paragraph"로 통일 — 헤더 노드가 섞여 있어도 병합된
            # 결과물은 더 이상 순수 헤더 하나가 아니라 본문을 포함하기 때문.
            merged_text = "\n".join(n.text for n in buffer if n.text.strip())
            pages = sorted({n.page_number for n in buffer if n.page_number is not None})
            merged_node = replace(buffer[0], text=merged_text, node_type="paragraph")
            groups.append((pages, merged_node))
        buffer.clear()

    for node in nodes:
        if node.node_type == "table":
            # 표는 절대 병합하지 않는다 — 지금까지 쌓인 버퍼를 먼저 확정하고,
            # 표 노드는 항상 자기 혼자만의 그룹으로 그대로 통과시킨다.
            flush()
            pages = [node.page_number] if node.page_number is not None else []
            groups.append((pages, node))
            continue
        if buffer and buffer[-1].section_path == node.section_path:
            # 직전 노드와 같은 섹션이면, 합쳐도 max_size(=chunk_size)를 넘지
            # 않는 한도 안에서만 버퍼에 계속 쌓는다.
            current_length = sum(len(n.text) for n in buffer) + len(buffer)
            if current_length + len(node.text) <= max_size:
                buffer.append(node)
                continue
        # 섹션이 바뀌었거나, 합치면 max_size를 넘어가는 경우 — 지금까지의
        # 버퍼를 하나의 그룹으로 확정하고, 이 노드부터 새 버퍼를 시작한다.
        flush()
        buffer.append(node)
    flush()  # 마지막에 남은 버퍼도 잊지 말고 확정
    return groups


def _split_legacy_fallback_chain(text: str, *, size: int, overlap: int) -> _FallbackResult:
    diagnostics: list[str] = []
    for strategy, splitter in (("recursive", split_recursive), ("fixed", split_fixed)):
        try:
            parts = splitter(text, size=size, overlap=overlap)
        except Exception as exc:  # noqa: BLE001
            diagnostics.append(f"{strategy} fallback failed: {exc or exc.__class__.__name__}")
            continue
        if parts:
            return _FallbackResult(parts=parts, strategy=strategy, diagnostics=diagnostics)
        diagnostics.append(f"{strategy} fallback produced no chunks")
    raise SemanticChunkingError("All fallback chunking strategies failed: " + "; ".join(diagnostics))


def _default_options() -> ChunkingOptions:
    return ChunkingOptions(
        chunk_strategy=settings.chunk_strategy,
        chunk_strategy_version=settings.chunk_strategy_version,
        semantic_threshold=settings.semantic_threshold,
        semantic_min_chunk_size=settings.semantic_min_chunk_size,
    )


def _infer_structure_type(node: ParsedNode, article_number: str | None) -> str:
    if node.node_type == "table":
        return "table"
    if article_number:
        return "article"
    if node.node_type == "section":
        return "section"
    return "paragraph"


def _has_numbers(text: str) -> bool:
    numbers = re.findall(r"\d[\d,\.]+", text)
    return len(numbers) >= 3
