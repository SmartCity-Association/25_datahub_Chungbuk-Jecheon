"""LangGraph topology builders for rag-worker tenants."""

from __future__ import annotations

import functools

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.graphs.edges import (
    _decide_after_analyze,
    _decide_after_dataset_candidates,
    _decide_after_dataset_match,
    _decide_after_fallback_safety,
    _decide_after_generate,
    _decide_after_hallucination,
    _decide_after_input_guard,
    _decide_after_relevance,
    _decide_after_retrieve,
    _decide_after_sql_execute,
    _decide_after_sql_generate,
    _decide_after_sql_validate,
)
from app.graphs.nodes import (
    analyze,
    dataset_candidates,
    dataset_match,
    embed,
    fallback_regenerate_hint,
    fallback_safety_check,
    finalize,
    general_pack,
    generate,
    guard_block,
    hallucination_check,
    input_guard,
    nl2sql_pack,
    nl2sql_rag_fallback,
    nl2sql_verify_answer,
    output_guard,
    pack,
    persist_turn,
    query_rewrite,
    rag_fallback_node,
    regenerate_hint,
    relevance_check,
    rerank,
    retrieve,
    sql_execute,
    sql_generate,
    sql_validate,
    suggest_follow_ups,
)
from app.graphs.state import RagState
from app.prompts.base import PromptBundle

AGENTIC_NODES: tuple[str, ...] = (
    "input_guard",
    "guard_block",
    "analyze",
    "dataset_candidates",
    "dataset_match",
    "sql_generate",
    "sql_validate",
    "sql_execute",
    "nl2sql_pack",
    "nl2sql_rag_fallback",
    "nl2sql_verify_answer",
    "general_pack",
    # "typo_rewrite",
    "embed",
    "retrieve",
    "rag_fallback_node",
    "fallback_safety_check",
    "fallback_regenerate_hint",
    "rerank",
    "relevance_check",
    "query_rewrite",
    "pack",
    "generate",
    "hallucination_check",
    "regenerate_hint",
    "output_guard",
    "persist_turn",
    "finalize",
    "suggest_follow_ups",
)


def build_agentic_graph(
    prompts: PromptBundle,
    checkpointer: BaseCheckpointSaver | None = None,
) -> CompiledStateGraph:
    """Assemble the agentic DAG for a given tenant."""
    sg: StateGraph = StateGraph(RagState)
    sg.add_node("input_guard", input_guard)
    sg.add_node("guard_block", functools.partial(guard_block, prompts=prompts))
    sg.add_node("analyze", functools.partial(analyze, prompts=prompts))
    sg.add_node("dataset_candidates", dataset_candidates)
    sg.add_node("dataset_match", dataset_match)
    sg.add_node("sql_generate", sql_generate)
    sg.add_node("sql_validate", sql_validate)
    sg.add_node("sql_execute", sql_execute)
    sg.add_node("nl2sql_pack", nl2sql_pack)
    sg.add_node("nl2sql_rag_fallback", nl2sql_rag_fallback)
    sg.add_node("nl2sql_verify_answer", nl2sql_verify_answer)
    sg.add_node("general_pack", functools.partial(general_pack, prompts=prompts))
    # 한국어 오타 수정이 다시 필요할 때 이 노드를 다시 활성화.
    # sg.add_node(
    #     "typo_rewrite", functools.partial(typo_rewrite, prompts=prompts)
    # )
    sg.add_node("embed", embed)
    sg.add_node("retrieve", retrieve)
    sg.add_node(
        "rag_fallback_node",
        functools.partial(rag_fallback_node, prompts=prompts),
    )
    sg.add_node(
        "fallback_safety_check",
        functools.partial(fallback_safety_check, prompts=prompts),
    )
    sg.add_node("fallback_regenerate_hint", fallback_regenerate_hint)
    sg.add_node("rerank", rerank)
    sg.add_node("relevance_check", relevance_check)
    sg.add_node(
        "query_rewrite", functools.partial(query_rewrite, prompts=prompts)
    )
    sg.add_node("pack", functools.partial(pack, prompts=prompts))
    sg.add_node("generate", functools.partial(generate, buffered=True))
    sg.add_node(
        "hallucination_check",
        functools.partial(hallucination_check, prompts=prompts),
    )
    sg.add_node("regenerate_hint", regenerate_hint)
    sg.add_node("output_guard", output_guard)
    sg.add_node("persist_turn", persist_turn)
    sg.add_node("finalize", finalize)
    sg.add_node(
        "suggest_follow_ups",
        functools.partial(suggest_follow_ups, prompts=prompts),
    )

    sg.add_edge(START, "input_guard")
    sg.add_conditional_edges(
        "input_guard",
        _decide_after_input_guard,
        {"continue": "analyze", "block": "guard_block"},
    )
    sg.add_edge("guard_block", END)
    sg.add_conditional_edges(
        "analyze",
        _decide_after_analyze,
        {
            "general": "general_pack",
            "rag": "embed",
            "nl2sql": "dataset_candidates",
        },
    )
    sg.add_conditional_edges(
        "dataset_candidates",
        _decide_after_dataset_candidates,
        {"match": "dataset_match", "rag": "nl2sql_rag_fallback", "finish": "output_guard"},
    )
    sg.add_conditional_edges(
        "dataset_match",
        _decide_after_dataset_match,
        {"generate_sql": "sql_generate", "rag": "nl2sql_rag_fallback", "finish": "output_guard"},
    )
    sg.add_conditional_edges(
        "sql_generate",
        _decide_after_sql_generate,
        {"validate": "sql_validate", "rag": "nl2sql_rag_fallback", "finish": "output_guard"},
    )
    sg.add_conditional_edges(
        "sql_validate",
        _decide_after_sql_validate,
        {"execute": "sql_execute", "rag": "nl2sql_rag_fallback", "finish": "output_guard"},
    )
    sg.add_conditional_edges(
        "sql_execute",
        _decide_after_sql_execute,
        {"generate": "nl2sql_pack", "rag": "nl2sql_rag_fallback", "finish": "output_guard"},
    )
    sg.add_edge("nl2sql_rag_fallback", "embed")
    sg.add_edge("nl2sql_pack", "generate")
    sg.add_edge("general_pack", "generate")
    # sg.add_edge("analyze", "typo_rewrite")
    # sg.add_edge("typo_rewrite", "embed")
    sg.add_edge("embed", "retrieve")
    sg.add_conditional_edges(
        "retrieve",
        _decide_after_retrieve,
        {"rerank": "rerank", "rag_fallback": "rag_fallback_node"},
    )
    sg.add_edge("rag_fallback_node", "generate")
    sg.add_edge("rerank", "relevance_check")
    sg.add_conditional_edges(
        "relevance_check",
        _decide_after_relevance,
        {
            "pack": "pack",
            "rewrite": "query_rewrite",
            "rag_fallback": "rag_fallback_node",
        },
    )
    sg.add_edge("query_rewrite", "embed")
    sg.add_edge("pack", "generate")
    sg.add_conditional_edges(
        "generate",
        _decide_after_generate,
        {
            "hallucination_check": "hallucination_check",
            "fallback_safety_check": "fallback_safety_check",
            "nl2sql_verify": "nl2sql_verify_answer",
            "finalize": "output_guard",
        },
    )
    sg.add_edge("nl2sql_verify_answer", "output_guard")
    sg.add_conditional_edges(
        "fallback_safety_check",
        _decide_after_fallback_safety,
        {
            "finalize": "output_guard",
            "regenerate": "fallback_regenerate_hint",
        },
    )
    sg.add_edge("fallback_regenerate_hint", "rag_fallback_node")
    sg.add_conditional_edges(
        "hallucination_check",
        _decide_after_hallucination,
        {"finalize": "output_guard", "regenerate": "regenerate_hint"},
    )
    sg.add_edge("regenerate_hint", "pack")
    sg.add_edge("output_guard", "persist_turn")
    sg.add_edge("persist_turn", "finalize")
    sg.add_edge("finalize", "suggest_follow_ups")
    sg.add_edge("suggest_follow_ups", END)

    return sg.compile(checkpointer=checkpointer)
