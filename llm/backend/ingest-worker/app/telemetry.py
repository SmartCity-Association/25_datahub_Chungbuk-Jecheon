from __future__ import annotations

import logging
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from inspect import isgeneratorfunction
from typing import Any, ParamSpec, TypeVar

logger = logging.getLogger(__name__)

_STACK: ContextVar[list[Any] | None] = ContextVar(
    "ingest_worker_langfuse_stack",
    default=None,
)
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


def _create_langfuse_client(*, public_key: str, secret_key: str, base_url: str) -> Any:
    from langfuse import Langfuse

    try:
        return Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            base_url=base_url,
        )
    except TypeError:
        return Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=base_url,
        )


class LangfuseTelemetry:
    """Lazy Langfuse init avoids import cycles if ``app.config`` loads modules
    that import this package before ``settings`` is assigned."""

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
            logger.warning("langfuse_init_failed", extra={"error": str(exc)})

    @property
    def enabled(self) -> bool:
        self._ensure_client()
        return self._client is not None

    def _push(self, item: Any) -> None:
        s = list(_STACK.get() or [])
        s.append(item)
        _STACK.set(s)

    def _pop(self) -> None:
        s = list(_STACK.get() or [])
        if s:
            s.pop()
            _STACK.set(s)

    def _parent(self) -> Any | None:
        s = _STACK.get() or []
        return s[-1] if s else None

    @contextmanager
    def trace(
        self,
        *,
        name: str,
        metadata: dict[str, Any] | None = None,
        input_payload: Any | None = None,
    ):
        if not self.enabled:
            yield None
            return
        from langfuse import propagate_attributes

        meta = metadata or {}
        trace_obj: Any | None = None
        with propagate_attributes(
            trace_name=name,
            metadata=_baggage_metadata(meta) or None,
        ):
            try:
                start_current = getattr(self._client, "start_as_current_observation", None)
                if callable(start_current):
                    cm = start_current(
                        as_type="span",
                        name=name,
                        metadata=meta,
                        input=input_payload,
                    )
                    trace_obj = cm.__enter__()
                else:
                    cm = None
                    trace_obj = self._client.start_observation(
                        name=name,
                        metadata=meta,
                        input=input_payload,
                    )
            except Exception as exc:
                logger.warning(
                    "langfuse_trace_start_failed",
                    extra={"trace_name": name, "error": str(exc)},
                )
                cm = None
                yield None
                return
            self._push(trace_obj)
            try:
                body_exc: BaseException | None = None
                try:
                    yield trace_obj
                except BaseException as exc:
                    body_exc = exc
                    raise
            finally:
                if cm is not None:
                    try:
                        cm.__exit__(
                            type(body_exc) if body_exc is not None else None,
                            body_exc,
                            body_exc.__traceback__ if body_exc is not None else None,
                        )
                    except Exception:
                        logger.warning("langfuse_trace_end_failed")
                else:
                    end_fn = getattr(trace_obj, "end", None)
                    if callable(end_fn):
                        try:
                            end_fn()
                        except Exception:
                            logger.warning("langfuse_trace_end_failed")
                self._pop()

    @contextmanager
    def span(
        self,
        name: str,
        *,
        metadata: dict[str, Any] | None = None,
        model: str | None = None,
        input_payload: Any | None = None,
    ):
        if not self.enabled:
            yield None
            return
        parent = self._parent()
        if parent is None:
            yield None
            return
        span_obj: Any | None = None
        pushed = False
        kind = _model_observation_kind(name, model)
        common: dict[str, Any] = {
            "name": name,
            "metadata": metadata or {},
            "input": input_payload,
        }
        try:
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
            logger.warning(
                "langfuse_span_start_failed",
                extra={"span_name": name, "error": str(exc)},
            )
        try:
            yield span_obj
        finally:
            end_fn = getattr(span_obj, "end", None)
            if callable(end_fn):
                try:
                    end_fn()
                except Exception:
                    logger.warning("langfuse_span_end_failed")
            if pushed:
                self._pop()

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
                extra={"error": str(exc), "error_type": type(exc).__name__},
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
        """Decorate simple sync/generator functions with a Langfuse span."""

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
