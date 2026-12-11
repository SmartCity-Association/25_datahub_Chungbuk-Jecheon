"""LangGraph nodes for the NL2SQL path.

Datasets are either CSV uploads stored in our NL2SQL schema or tables of the
external datamart. Each dataset carries its ``source`` and ``schema``, so the
same nodes prompt, validate and execute against the right database.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from common.logging import get_logger

from app.graphs.state import RagState
from app.nl2sql.catalog import list_dataset_candidates
from app.nl2sql.database import SOURCE_NL2SQL
from app.nl2sql.errors import (
    Nl2SqlCatalogError,
    Nl2SqlConfigurationError,
    Nl2SqlExecutionError,
    Nl2SqlTimeoutError,
    Nl2SqlValidationError,
)
from app.nl2sql.executor import execute_validated_sql
from app.nl2sql.join_inference import infer_join_policy
from app.nl2sql.numeric_fidelity import verify_numeric_fidelity
from app.nl2sql.validator import validate_sql
from app.prompts.base import PromptBundle
from app.telemetry import telemetry

logger = get_logger(__name__)

_NOT_FOUND_MESSAGE = "일치하는 데이터를 찾지 못했습니다"
_REJECTED_MESSAGE = "요청하신 조회는 처리할 수 없습니다"
_TIMEOUT_MESSAGE = "조회 시간이 초과되었습니다"
_EXECUTION_ERROR_MESSAGE = "조회 중 오류가 발생했습니다"
_MATCH_ERROR_MESSAGE = "조회할 자료를 확인하는 중 오류가 발생했습니다"
_EMPTY_RESULT_MESSAGE = "조건에 맞는 데이터가 없습니다"


def _terminal(status: str, message: str, **extra: Any) -> RagState:
    return {
        "nl2sql_status": status,
        "nl2sql_reason": "",
        "answer": message,
        "hits": [],
        "sources": [],
        "follow_up_questions": [],
        "buffered_tokens": [message],
        **extra,
    }


def _dataset_match_error(reason: str, *, error_type: str | None = None) -> RagState:
    """A failed selection is not evidence that the catalog has no matching data."""
    metadata = {"status": "match_error", "reason": reason}
    if error_type:
        metadata["error_type"] = error_type
    logger.warning("nl2sql_dataset_match_invalid", **metadata)
    telemetry.event("rag_worker.nl2sql.dataset_match_invalid", metadata=metadata)
    return _terminal("match_error", _MATCH_ERROR_MESSAGE, nl2sql_reason=reason)


def nl2sql_rag_fallback(state: RagState) -> RagState:
    """Continue an unmatched, ambiguous, unanswerable, or empty lookup through RAG."""
    status = state.get("nl2sql_status")
    telemetry.event(
        "rag_worker.nl2sql.rag_fallback",
        metadata={
            "nl2sql_status": status,
            "reason": state.get("nl2sql_reason"),
            "candidate_count": len(state.get("dataset_candidates") or []),
        },
    )
    return {
        "intent": "rag",
        "intent_type": "rag_query",
        "nl2sql_rag_fallback": True,
        "answer": "",
        "buffered_tokens": [],
        "messages": [],
        "hits": [],
        "reranked_hits": [],
        "sources": [],
        "follow_up_questions": [],
        # is_fallback is reserved for RAG's no-document generation path.
        "is_fallback": False,
        "rewrite_count": 0,
        "regenerate_count": 0,
        "regenerate_hint_active": False,
    }


def _strict_json_object(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("LLM response is not a JSON object") from exc
    if not isinstance(value, dict):
        raise ValueError("LLM response is not a JSON object")
    return value


def _update_observation_output(observation: Any, output: dict[str, Any]) -> None:
    """Best-effort Langfuse output update that never affects query handling."""
    if observation is None:
        return
    update = getattr(observation, "update", None)
    if not callable(update):
        return
    try:
        update(output=output)
    except Exception as exc:
        logger.warning(
            "nl2sql_telemetry_update_failed",
            error_type=type(exc).__name__,
        )


def _prompt_text(state: RagState, field_name: str) -> str:
    prompts = state.get("prompts")
    if not isinstance(prompts, PromptBundle):
        raise ValueError("NL2SQL prompt bundle is missing")
    value = getattr(prompts, field_name, "")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"NL2SQL prompt is missing: {field_name}")
    return value.strip()


def _schema_of(dataset: dict[str, Any]) -> str:
    from app.config import settings

    return str(dataset.get("schema") or settings.nl2sql_schema)


def _source_of(dataset: dict[str, Any]) -> str:
    return str(dataset.get("source") or SOURCE_NL2SQL)


def _selected_datasets(state: RagState) -> list[dict[str, Any]]:
    datasets = state.get("matched_datasets") or []
    if datasets:
        return datasets
    dataset = state.get("matched_dataset")
    return [dataset] if dataset else []


def dataset_candidates(state: RagState) -> RagState:
    """Load the latest datasets visible to the verified caller role."""
    emit = state.get("emit_phase")
    if emit is not None:
        emit("analysis", {"stage": "dataset_candidates"})

    try:
        with telemetry.span(
            "rag_worker.node.nl2sql.dataset_candidates",
            metadata={"node": "dataset_candidates", "user_role": state.get("user_role")},
        ):
            candidates = list_dataset_candidates(state.get("user_role"))
    except (Nl2SqlConfigurationError, Nl2SqlCatalogError) as exc:
        logger.warning(
            "nl2sql_candidates_failed",
            error_type=type(exc).__name__,
            user_role=state.get("user_role"),
        )
        telemetry.event(
            "rag_worker.nl2sql.candidates_failed",
            metadata={"error_type": type(exc).__name__},
        )
        return _terminal("catalog_error", _MATCH_ERROR_MESSAGE, nl2sql_reason="catalog_lookup_failed")

    telemetry.event(
        "rag_worker.nl2sql.candidates_summary",
        metadata={"candidate_count": len(candidates)},
    )
    if not candidates:
        return _terminal("not_found", _NOT_FOUND_MESSAGE, nl2sql_reason="no_accessible_datasets")
    return {
        "nl2sql_status": "candidates_ready",
        "nl2sql_reason": "",
        "dataset_candidates": candidates,
        "matched_dataset": None,
        "matched_datasets": [],
        "join_policy": None,
        "hits": [],
        "sources": [],
        "follow_up_questions": [],
    }


def dataset_match(state: RagState) -> RagState:
    """Let the LLM choose accessible datasets by title and description."""
    from app.config import settings

    candidates = state.get("dataset_candidates") or []
    catalog_payload = [
        {
            "dataset_id": candidate["dataset_id"],
            "document_title": candidate["document_title"],
            "description": candidate["description"],
        }
        for candidate in candidates
    ]
    if not settings.nl2sql_join_enabled:
        join_status = "disabled"
    elif len(candidates) < 2:
        join_status = "insufficient_accessible_datasets"
    else:
        join_status = "ready"
    prompt_bundle = state.get("prompts")
    match_prompt_source = next((
        item.source for item in getattr(prompt_bundle, "loaded_prompts", ())
        if item.key.value == "nl2sql_dataset_match"
    ), getattr(prompt_bundle, "source", "local"))
    logger.info(
        "nl2sql_join_context",
        join_status=join_status,
        join_enabled=settings.nl2sql_join_enabled,
        selection_mode="llm",
        candidate_count=len(candidates),
        user_role=state.get("user_role"),
        tenant_id=settings.tenant_id,
        prompt_provider=settings.prompt_provider,
        dataset_match_prompt_source=match_prompt_source,
    )
    llm = state["llm"]
    failure_reason = "prompt_error"
    try:
        messages = [
            {
                "role": "system",
                "content": _prompt_text(state, "nl2sql_dataset_match_prompt"),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": state.get("question") or state.get("original_question", ""),
                        "datasets": catalog_payload,
                        "join": {"enabled": settings.nl2sql_join_enabled, "max_tables": 2},
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        with telemetry.span(
            "rag_worker.node.nl2sql.dataset_match",
            input_payload={"messages": messages},
            metadata={"node": "dataset_match", "candidate_count": len(candidates)},
            model=getattr(llm, "model", None),
        ) as observation:
            failure_reason = "llm_error"
            raw = llm.chat(messages, state.get("token_save", False))
            _update_observation_output(observation, {"raw_response": raw})
        failure_reason = "invalid_json"
        payload = _strict_json_object(raw)
    except Exception as exc:
        return _dataset_match_error(failure_reason, error_type=type(exc).__name__)

    result = payload.get("result")
    by_id = {candidate["dataset_id"]: candidate for candidate in candidates}
    if result == "matched":
        requested = payload.get("dataset_ids") if "dataset_ids" in payload else [payload.get("dataset_id")]
        if (
            ("dataset_ids" in payload and "dataset_id" in payload)
            or not isinstance(requested, list)
            or not 1 <= len(requested) <= 2
            or any(isinstance(item, bool) or not isinstance(item, int) or item not in by_id for item in requested)
            or len(set(requested)) != len(requested)
        ):
            return _dataset_match_error("invalid_dataset_ids")
        selected = [by_id[item] for item in requested]
        if len(selected) == 2 and (
            not settings.nl2sql_join_enabled
            or selected[0]["table_name"] == selected[1]["table_name"]
            # A CSV dataset and a datamart table live in different databases.
            or _source_of(selected[0]) != _source_of(selected[1])
        ):
            return _terminal("rejected", _REJECTED_MESSAGE)
        matched = selected[0]
        logger.info(
            "nl2sql_dataset_matched",
            document_id=matched["document_id"],
            document_title=matched["document_title"],
            data_source_type=_source_of(matched),
            schema_name=_schema_of(matched),
            table_name=matched["table_name"],
            user_role=state.get("user_role"),
            status="matched",
            document_ids=[item["document_id"] for item in selected],
            selected_dataset_count=len(selected),
            join_used=len(selected) == 2,
            join_status=join_status,
        )
        telemetry.event(
            "rag_worker.nl2sql.dataset_matched",
            metadata={
                "document_id": matched["document_id"],
                "document_title": matched["document_title"],
                "data_source_type": _source_of(matched),
                "schema_name": _schema_of(matched),
                "table_name": matched["table_name"],
                "user_role": state.get("user_role"),
                "status": "matched",
            },
        )
        return {
            "nl2sql_status": "matched", "nl2sql_reason": "",
            "matched_dataset": matched, "matched_datasets": selected,
        }

    if result == "ambiguous":
        requested_ids = payload.get("candidates")
        if not isinstance(requested_ids, list):
            return _dataset_match_error("invalid_candidates")
        valid_ids = [
            item for item in requested_ids if isinstance(item, int) and not isinstance(item, bool) and item in by_id
        ]
        valid_ids = list(dict.fromkeys(valid_ids))
        if not valid_ids:
            return _dataset_match_error("invalid_candidates")
        names = "\n".join(f"- {by_id[item]['document_title']}" for item in valid_ids)
        return _terminal(
            "ambiguous",
            (
                "현재 질문에 해당할 수 있는 데이터셋이 여러 개입니다.\n\n"
                f"{names}\n\n"
                "원하는 데이터셋이 목록에 있다면, 데이터셋명과 조회 내용을 함께 다시 질문해주세요."
            ),
            nl2sql_reason="dataset_match_ambiguous",
        )

    if result == "not_found":
        return _terminal("not_found", _NOT_FOUND_MESSAGE, nl2sql_reason="dataset_not_matched")
    return _dataset_match_error("invalid_result")


def sql_generate(state: RagState) -> RagState:
    """Generate one SELECT and let the model choose keys from the selected schemas."""
    from app.config import settings

    datasets = _selected_datasets(state)
    dataset = datasets[0] if datasets else {}

    def table_info(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "schema": _schema_of(item),
            "table_name": item.get("table_name"),
            "column_list": item.get("column_list") or "",
            "physical_column_list": item.get("physical_column_list") or "",
            "allowed_columns": item.get("allowed_columns") or [],
            "document_title": item.get("document_title") or "",
            "description": item.get("description") or "",
            "column_types": item.get("column_types") or {},
        }

    table_payload = {**table_info(dataset), "default_limit": settings.nl2sql_result_limit}
    if len(datasets) > 1:
        if len(datasets) != 2 or not settings.nl2sql_join_enabled:
            return _terminal("rejected", _REJECTED_MESSAGE, nl2sql_reason="sql_generation_failed")
        table_payload = {
            "tables": [table_info(item) for item in datasets],
            "join_constraints": {"type": "INNER", "max_tables": 2, "key_selection": "llm"},
            "default_limit": settings.nl2sql_result_limit,
        }
    llm = state["llm"]
    failure_stage = "prompt_setup"
    try:
        messages = [
            {
                "role": "system",
                "content": _prompt_text(state, "nl2sql_sql_generate_prompt"),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": state.get("question") or state.get("original_question", ""),
                        "table_info": table_payload,
                    },
                    ensure_ascii=False,
                ),
            },
        ]
        with telemetry.span(
            "rag_worker.node.nl2sql.sql_generate",
            input_payload={"messages": messages},
            metadata={"node": "sql_generate", "column_count": len(dataset.get("allowed_columns") or [])},
            model=getattr(llm, "model", None),
        ) as observation:
            failure_stage = "llm_call"
            raw = llm.chat(messages, state.get("token_save", False))
            _update_observation_output(observation, {"raw_response": raw})
        failure_stage = "response_json"
        payload = _strict_json_object(raw)
        failure_stage = "response_fields"
        generated_sql = payload.get("sql")
        explanation = payload.get("explanation")
        if generated_sql == "" and isinstance(explanation, str) and explanation.strip():
            clarification = payload.get("clarification")
            if isinstance(clarification, str) and 0 < len(clarification.strip()) <= 400:
                return _terminal("ambiguous", clarification.strip(), nl2sql_reason="sql_generation_ambiguous")
            return _terminal(
                "unsupported",
                "현재 등록된 자료로는 요청하신 조건을 확인할 수 없습니다. "
                "조회할 지역·기간·지표 또는 정주환경 테마를 구체적으로 알려주세요.",
                nl2sql_reason="sql_generation_unsupported",
            )
        if not isinstance(generated_sql, str) or not generated_sql.strip():
            raise ValueError("sql must be a non-empty string")
        if not isinstance(explanation, str) or not explanation.strip():
            raise ValueError("explanation must be a non-empty string")
    except Exception as exc:
        # Local validation messages contain fixed diagnostics, never model
        # output. Provider exceptions may contain request details; log only
        # their type and stage instead of copying that text into the log.
        reason = str(exc) if failure_stage != "llm_call" else "LLM call failed"
        logger.warning(
            "nl2sql_sql_generate_invalid", error_type=type(exc).__name__,
            failure_stage=failure_stage, reason=reason, selected_dataset_count=len(datasets),
        )
        telemetry.event(
            "rag_worker.nl2sql.sql_generate_invalid",
            metadata={"error_type": type(exc).__name__, "failure_stage": failure_stage, "reason": reason},
        )
        return _terminal("rejected", _REJECTED_MESSAGE, nl2sql_reason="sql_generation_failed")

    generated_sql = generated_sql.strip()
    logger.info(
        "nl2sql_sql_generated",
        document_id=dataset.get("document_id"),
        data_source_type=_source_of(dataset),
        schema_name=_schema_of(dataset),
        table_name=dataset.get("table_name"),
        generated_sql=generated_sql,
        user_role=state.get("user_role"),
        status="sql_generated",
    )
    return {
        "nl2sql_status": "sql_generated",
        "generated_sql": generated_sql,
        "sql_explanation": explanation.strip(),
    }


def sql_validate(state: RagState) -> RagState:
    """Apply the backend AST whitelist and enforce the result limit."""
    from app.config import settings

    datasets = _selected_datasets(state)
    dataset = datasets[0] if datasets else {}
    allowed_columns = {
        column for column in dataset.get("allowed_columns") or [] if isinstance(column, str) and column
    }
    try:
        join_kwargs: dict[str, Any] = {}
        policy = None
        if len(datasets) > 1:
            if not settings.nl2sql_join_enabled:
                raise Nl2SqlValidationError("JOIN is disabled")
            policy = infer_join_policy(
                state.get("generated_sql") or "", schema_name=_schema_of(dataset), datasets=datasets,
                source=_source_of(dataset),
            )
            join_kwargs = {
                "allowed_tables": {item["table_name"]: set(item["allowed_columns"]) for item in datasets},
                "join_policy": policy,
            }
        with telemetry.span(
            "rag_worker.node.nl2sql.sql_validate",
            input_payload={
                "document_id": dataset.get("document_id"),
                "schema_name": _schema_of(dataset),
                "table_name": dataset.get("table_name"),
                "generated_sql": state.get("generated_sql") or "",
            },
            metadata={"node": "sql_validate", "allowed_column_count": len(allowed_columns)},
        ) as observation:
            validated_sql = validate_sql(
                state.get("generated_sql") or "",
                schema_name=_schema_of(dataset),
                table_name=str(dataset.get("table_name") or ""),
                allowed_columns=allowed_columns,
                max_rows=settings.nl2sql_result_limit,
                question=str(state.get("question") or state.get("original_question") or ""),
                **join_kwargs,
            )
            if policy is not None:
                logger.info(
                    "nl2sql_join_inferred", one_table=policy.one_table, many_table=policy.many_table,
                    key_pairs=list(policy.key_pairs),
                    cardinality="one_to_one" if policy.one_to_one else "one_to_many",
                )
            _update_observation_output(
                observation,
                {"status": "validated", "validated_sql": validated_sql},
            )
    except Nl2SqlValidationError as exc:
        logger.warning(
            "nl2sql_sql_rejected",
            document_id=dataset.get("document_id"),
            schema_name=_schema_of(dataset),
            table_name=dataset.get("table_name"),
            generated_sql=state.get("generated_sql") or "",
            reason=str(exc),
            user_role=state.get("user_role"),
            status="rejected",
        )
        telemetry.event(
            "rag_worker.nl2sql.sql_rejected",
            metadata={
                "document_id": dataset.get("document_id"),
                "schema_name": _schema_of(dataset),
                "table_name": dataset.get("table_name"),
                "generated_sql": state.get("generated_sql") or "",
                "reason": str(exc),
                "status": "rejected",
            },
        )
        return _terminal("rejected", _REJECTED_MESSAGE, nl2sql_reason="sql_validation_failed")
    logger.info(
        "nl2sql_sql_validated",
        document_id=dataset.get("document_id"),
        schema_name=_schema_of(dataset),
        table_name=dataset.get("table_name"),
        validated_sql=validated_sql,
        user_role=state.get("user_role"),
        status="validated",
    )
    return {
        "nl2sql_status": "validated", "validated_sql": validated_sql,
        "join_policy": asdict(policy) if policy is not None else None,
    }


def sql_execute(state: RagState) -> RagState:
    """Execute validated SQL and record its result in the success log."""

    dataset = state.get("matched_dataset") or {}
    validated_sql = state.get("validated_sql") or ""
    try:
        with telemetry.span(
            "rag_worker.node.nl2sql.sql_execute",
            input_payload={
                "document_id": dataset.get("document_id"),
                "schema_name": _schema_of(dataset),
                "table_name": dataset.get("table_name"),
                "validated_sql": validated_sql,
            },
            metadata={
                "node": "sql_execute",
                "document_id": dataset.get("document_id"),
                "data_source_type": _source_of(dataset),
            },
        ):
            result = execute_validated_sql(validated_sql, source=_source_of(dataset))
    except Nl2SqlTimeoutError:
        logger.warning(
            "nl2sql_sql_timeout",
            document_id=dataset.get("document_id"),
            schema_name=_schema_of(dataset),
            table_name=dataset.get("table_name"),
            validated_sql=validated_sql,
            user_role=state.get("user_role"),
            status="timeout",
        )
        return _terminal("timeout", _TIMEOUT_MESSAGE)
    except (Nl2SqlConfigurationError, Nl2SqlExecutionError) as exc:
        logger.warning(
            "nl2sql_sql_execution_failed",
            document_id=dataset.get("document_id"),
            schema_name=_schema_of(dataset),
            table_name=dataset.get("table_name"),
            validated_sql=validated_sql,
            user_role=state.get("user_role"),
            error_type=type(exc).__name__,
            status="execution_error",
        )
        return _terminal("execution_error", _EXECUTION_ERROR_MESSAGE)

    row_count = int(result["row_count"])
    execution_time_ms = int(result["execution_time_ms"])
    logger.info(
        "nl2sql_sql_executed",
        document_id=dataset.get("document_id"),
        schema_name=_schema_of(dataset),
        table_name=dataset.get("table_name"),
        validated_sql=validated_sql,
        user_role=state.get("user_role"),
        row_count=row_count,
        result_data=result["data"],
        execution_time_ms=execution_time_ms,
        status="empty" if row_count == 0 else "success",
    )
    telemetry.event(
        "rag_worker.nl2sql.sql_execution_summary",
        metadata={"row_count": row_count, "execution_time_ms": execution_time_ms},
    )
    if row_count == 0:
        return _terminal(
            "empty",
            _EMPTY_RESULT_MESSAGE,
            sql_row_count=0,
            sql_execution_time_ms=execution_time_ms,
            nl2sql_reason="sql_result_empty",
        )
    return {
        "nl2sql_status": "success",
        "sql_result_data": result["data"],
        "sql_row_count": row_count,
        "sql_execution_time_ms": execution_time_ms,
    }


def nl2sql_pack(state: RagState) -> RagState:
    """Build the result-grounded answer prompt without conversation history."""
    prompts = state.get("prompts")
    if not isinstance(prompts, PromptBundle):
        raise ValueError("NL2SQL prompt bundle is missing")
    system_prompt = _prompt_text(state, "nl2sql_answer_prompt").replace("{domain_name}", prompts.domain_name)
    descriptions = [
        {"title": item.get("document_title", ""), "description": item.get("description", "")}
        for item in _selected_datasets(state)
    ]
    messages = [
        {
            "role": "system",
            "content": system_prompt,
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "original_question": state.get("original_question") or state.get("question", ""),
                    "query_question": state.get("question", ""),
                    "dataset_descriptions": descriptions,
                    "rows": state.get("sql_result_data") or [],
                },
                ensure_ascii=False,
            ),
        },
    ]
    return {"messages": messages}


def nl2sql_verify_answer(state: RagState) -> RagState:
    """Log numeric agreement without changing the answer or stream buffer."""
    question = state.get("original_question") or state.get("question", "")
    rows = state.get("sql_result_data") or []
    answer = state.get("answer") or ""
    result = verify_numeric_fidelity(question=question, rows=rows, answer=answer)
    logger.info(
        "nl2sql_numeric_fidelity_checked",
        verified=result.verified,
        corrected=result.corrected,
        method=result.method,
        db_number_count=result.db_number_count,
        answer_number_count=result.answer_number_count,
        unexpected_number_count=result.unexpected_number_count,
        missing_number_count=result.missing_number_count,
    )
    telemetry.event(
        "rag_worker.nl2sql.numeric_fidelity",
        metadata={
            "verified": result.verified,
            "corrected": result.corrected,
            "method": result.method,
            "db_number_count": result.db_number_count,
            "answer_number_count": result.answer_number_count,
            "unexpected_number_count": result.unexpected_number_count,
            "missing_number_count": result.missing_number_count,
        },
    )
    return {
        "numeric_fidelity_verified": result.verified,
        "numeric_fidelity_corrected": result.corrected,
        "numeric_fidelity_method": result.method,
    }
