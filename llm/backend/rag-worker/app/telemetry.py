from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from inspect import isgeneratorfunction
from typing import Any, ParamSpec, TypeVar

from common.logging import get_logger
from common.privacy import redact_pii

logger = get_logger(__name__)

_ACTIVE_STACK: ContextVar[list[Any] | None] = ContextVar(
    "rag_worker_langfuse_stack",
    default=None,
)
_HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
_HEX16_RE = re.compile(r"^[0-9a-f]{16}$")
P = ParamSpec("P")
R = TypeVar("R")
ObservedValue = dict[str, Any] | str | None
ObservedValueFactory = Callable[..., ObservedValue]


def _baggage_metadata(metadata: dict[str, Any]) -> dict[str, str]:
    return {k: str(v) for k, v in metadata.items()}


def _model_observation_kind(name: str, model: str | None) -> str | None:
    if not model:
        return None
    if "embed" in name.lower():
        return "embedding"
    return "generation"


def _trace_context_payload(trace_context: dict[str, Any] | None) -> dict[str, str] | None:
    """Convert cross-service trace metadata into Langfuse SDK trace_context."""
    if not trace_context:
        return None
    raw_trace_id = trace_context.get("trace_id") or trace_context.get("upstream_trace_id")
    if not raw_trace_id:
        return None
    trace_id = str(raw_trace_id).strip().lower()
    if not _HEX32_RE.fullmatch(trace_id):
        return None

    raw_parent_id = (
        trace_context.get("parent_span_id")
        or trace_context.get("parent_observation_id")
        or trace_context.get("observation_id")
    )
    parent_span_id = str(raw_parent_id).strip().lower() if raw_parent_id else ""
    if not _HEX16_RE.fullmatch(parent_span_id):
        parent_span_id = hashlib.sha256(trace_id.encode("utf-8")).hexdigest()[:16]
    return {"trace_id": trace_id, "parent_span_id": parent_span_id}


def _create_langfuse_client(*, public_key: str, secret_key: str, base_url: str) -> Any:
    from common.langfuse_privacy import create_langfuse_client

    return create_langfuse_client(public_key=public_key, secret_key=secret_key, base_url=base_url)


class LangfuseTelemetry:
    """Langfuse client is created lazily to avoid import cycles with ``app.config``.

    ``app.config`` validates tenants by importing ``app.graphs``, which imports
    ``base_nodes``, which imports this module — before ``settings`` exists.
    """

    def __init__(self) -> None:
        self._client: Any | None = None
        self._init_attempted: bool = False

    def _ensure_client(self) -> None:
        if self._init_attempted:
            return
        self._init_attempted = True
        from app.config import settings

        if not (
            settings.langfuse_public_key
            and settings.langfuse_secret_key
            and settings.langfuse_url
        ):
            return
        try:
            self._client = _create_langfuse_client(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                base_url=settings.langfuse_url,
            )
        except Exception as exc:
            logger.warning("langfuse_init_failed", error=str(exc))

    @property
    def enabled(self) -> bool:
        self._ensure_client()
        return self._client is not None

    def _push(self, item: Any) -> None:
        stack = list(_ACTIVE_STACK.get() or [])
        stack.append(item)
        _ACTIVE_STACK.set(stack)

    def _pop(self) -> None:
        stack = list(_ACTIVE_STACK.get() or [])
        if stack:
            stack.pop()
            _ACTIVE_STACK.set(stack)

    def _current_parent(self) -> Any | None:
        stack = _ACTIVE_STACK.get() or []
        return stack[-1] if stack else None

    @contextmanager
    def task_trace(
        self,
        *,
        name: str,
        input_payload: Any | None = None,
        metadata: dict[str, Any] | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
        trace_context: dict[str, Any] | None = None,
    ):
        if not self.enabled:
            yield None
            return
        from langfuse import propagate_attributes

        meta = redact_pii(metadata or {})
        trace_obj: Any | None = None
        sdk_trace_context = _trace_context_payload(trace_context)
        propagate_kwargs: dict[str, Any] = {
            "user_id": user_id,
            "session_id": session_id,
            "metadata": _baggage_metadata(meta) or None,
        }
        if not sdk_trace_context:
            propagate_kwargs["trace_name"] = name
        with propagate_attributes(
            **propagate_kwargs,
        ):
            start_current = getattr(self._client, "start_as_current_observation", None)
            if callable(start_current):
                kwargs: dict[str, Any] = {
                    "as_type": "span",
                    "name": name,
                    "input": redact_pii(input_payload),
                    "metadata": meta,
                }
                if sdk_trace_context:
                    kwargs["trace_context"] = sdk_trace_context
                try:
                    cm = start_current(**kwargs)
                    trace_obj = cm.__enter__()
                except Exception as exc:
                    logger.warning("langfuse_trace_start_failed", trace_name=name, error=str(exc))
                    yield None
                    return
                self._push(trace_obj)
                body_exc: BaseException | None = None
                try:
                    try:
                        yield trace_obj
                    except BaseException as exc:
                        body_exc = exc
                        raise
                    else:
                        body_exc = None
                finally:
                    try:
                        cm.__exit__(
                            type(body_exc) if body_exc is not None else None,
                            body_exc,
                            body_exc.__traceback__ if body_exc is not None else None,
                        )
                    except Exception:
                        logger.warning("langfuse_trace_end_failed")
                    self._pop()
                return

            try:
                kwargs = {
                    "name": name,
                    "input": redact_pii(input_payload),
                    "metadata": meta,
                }
                if sdk_trace_context:
                    kwargs["trace_context"] = sdk_trace_context
                trace_obj = self._client.start_observation(**kwargs)
            except Exception as exc:
                logger.warning("langfuse_trace_start_failed", trace_name=name, error=str(exc))
                yield None
                return
            self._push(trace_obj)
            try:
                yield trace_obj
            finally:
                try:
                    end_fn = getattr(trace_obj, "end", None)
                    if callable(end_fn):
                        end_fn()
                except Exception:
                    logger.warning("langfuse_trace_end_failed")
                self._pop()

    @contextmanager
    def span(
        self,
        name: str,
        *,
        input_payload: Any | None = None,
        metadata: dict[str, Any] | None = None,
        model: str | None = None,
    ):
        if not self.enabled:
            yield None
            return
        parent = self._current_parent()
        if parent is None:
            yield None
            return
        span_obj: Any | None = None
        pushed = False
        kind = _model_observation_kind(name, model)
        try:
            common: dict[str, Any] = {
                "name": name,
                "input": redact_pii(input_payload),
                "metadata": redact_pii(metadata or {}),
            }
            if kind == "embedding":
                span_obj = parent.start_observation(
                    **common,
                    as_type="embedding",
                    model=model,
                )
            elif kind == "generation":
                span_obj = parent.start_observation(
                    **common,
                    as_type="generation",
                    model=model,
                )
            else:
                span_obj = parent.start_observation(**common)
            self._push(span_obj)
            pushed = True
        except Exception as exc:
            logger.warning("langfuse_span_start_failed", span_name=name, error=str(exc))
        try:
            yield span_obj
        finally:
            try:
                end_fn = getattr(span_obj, "end", None)
                if callable(end_fn):
                    end_fn()
            except Exception:
                logger.warning("langfuse_span_end_failed")
            if pushed:
                self._pop()

    def set_trace_output(self, output_payload: Any) -> None:
        """Record the final answer on the task span and the self-hosted v3 trace.

        LangChain model callbacks record individual generations, but do not
        populate the distributed request's top-level output. The chat-api root
        can already have ended by the time the worker finishes streaming.
        """
        if not self.enabled:
            return
        stack = _ACTIVE_STACK.get() or []
        if not stack:
            return
        output = redact_pii(output_payload)
        # set_trace_io is the pinned SDK's legacy API for the v3 trace table.
        # update also keeps the actual worker observation useful on its own.
        for operation in ("update", "set_trace_io"):
            update_fn = getattr(stack[0], operation, None)
            if not callable(update_fn):
                continue
            try:
                update_fn(output=output)
            except Exception:
                logger.warning("langfuse_trace_output_failed", operation=operation)

    def _resolve_observed_value(
        self,
        value: ObservedValue | ObservedValueFactory,
        *args: Any,
        **kwargs: Any,
    ) -> ObservedValue:
        if not callable(value):
            return value
        try:
            return value(*args, **kwargs)
        except Exception as exc:
            logger.warning(
                "langfuse_observed_value_failed",
                error=str(exc),
                error_type=type(exc).__name__,
            )
            return None

    def observed(
        self,
        name: str,
        *,
        metadata: dict[str, Any] | Callable[..., dict[str, Any] | None] | None = None,
        model: str | Callable[..., str | None] | None = None,
        input_payload: Any | Callable[..., Any | None] | None = None,
    ) -> Callable[[Callable[P, R]], Callable[P, R]]:
        """Decorate simple sync/generator functions with a Langfuse span.

        Use this for leaf provider calls where observation boundaries are
        exactly function start/end. Prefer explicit ``with telemetry.span(...)``
        when the surrounding workflow needs conditional events or custom
        error/finally handling.
        """

        def decorator(func: Callable[P, R]) -> Callable[P, R]:
            if isgeneratorfunction(func):

                @wraps(func)
                def generator_wrapper(*args: P.args, **kwargs: P.kwargs):
                    resolved_metadata = self._resolve_observed_value(
                        metadata, *args, **kwargs,
                    )
                    resolved_model = self._resolve_observed_value(model, *args, **kwargs)
                    resolved_input = self._resolve_observed_value(
                        input_payload, *args, **kwargs,
                    )
                    with self.span(
                        name,
                        metadata=resolved_metadata if isinstance(resolved_metadata, dict) else None,
                        model=resolved_model if isinstance(resolved_model, str) else None,
                        input_payload=resolved_input,
                    ):
                        yield from func(*args, **kwargs)

                return generator_wrapper  # type: ignore[return-value]

            @wraps(func)
            def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                resolved_metadata = self._resolve_observed_value(
                    metadata, *args, **kwargs,
                )
                resolved_model = self._resolve_observed_value(model, *args, **kwargs)
                resolved_input = self._resolve_observed_value(
                    input_payload, *args, **kwargs,
                )
                with self.span(
                    name,
                    metadata=resolved_metadata if isinstance(resolved_metadata, dict) else None,
                    model=resolved_model if isinstance(resolved_model, str) else None,
                    input_payload=resolved_input,
                ):
                    return func(*args, **kwargs)

            return wrapper

        return decorator

    def get_langchain_callbacks(self) -> list[Any]:
        if not self.enabled:
            return []
        try:
            from langfuse.langchain import CallbackHandler

            return [CallbackHandler()]
        except Exception as exc:
            logger.warning("langfuse_callback_init_failed", error=str(exc))
            return []

    def event(self, name: str, *, metadata: dict[str, Any] | None = None) -> None:
        if not self.enabled:
            return
        parent = self._current_parent()
        if parent is None:
            return
        create_event = getattr(parent, "create_event", None)
        if callable(create_event):
            try:
                create_event(name=name, metadata=redact_pii(metadata or {}))
                return
            except Exception:
                logger.warning("langfuse_event_failed", event=name)
        event_fn = getattr(parent, "event", None)
        if callable(event_fn):
            try:
                event_fn(name=name, metadata=redact_pii(metadata or {}))
            except Exception:
                logger.warning("langfuse_event_failed", event=name)

    def score(
        self,
        name: str,
        *,
        value: float,
        trace_id: str | None = None,
        comment: str | None = None,
        metadata: dict[str, Any] | None = None,
        data_type: str = "NUMERIC",
    ) -> None:
        """Attach a bounded quality score to the active Langfuse trace."""
        if not self.enabled:
            return
        resolved_trace_id = (trace_id or "").strip()
        if not resolved_trace_id:
            parent = self._current_parent()
            resolved_trace_id = str(getattr(parent, "trace_id", "") or "").strip()
        if not resolved_trace_id:
            return

        create_fn = getattr(self._client, "create_score", None)
        if not callable(create_fn):
            return
        payload = {
            "name": name,
            "value": float(value),
            "trace_id": resolved_trace_id,
            "comment": redact_pii(comment),
            "data_type": data_type,
        }
        if metadata:
            payload["metadata"] = redact_pii(metadata)
        try:
            create_fn(**payload)
        except TypeError:
            payload.pop("metadata", None)
            try:
                create_fn(**payload)
            except Exception:
                logger.warning(
                    "langfuse_score_failed",
                    score_name=name,
                    trace_id=resolved_trace_id[:16],
                )
        except Exception:
            logger.warning(
                "langfuse_score_failed",
                score_name=name,
                trace_id=resolved_trace_id[:16],
            )

    def flush(self) -> None:
        if not self.enabled:
            return
        flush_fn = getattr(self._client, "flush", None)
        if callable(flush_fn):
            try:
                flush_fn()
            except Exception:
                logger.warning("langfuse_flush_failed")


telemetry = LangfuseTelemetry()
