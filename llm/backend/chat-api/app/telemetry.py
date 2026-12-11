from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from common.logging import get_logger
from common.privacy import redact_pii

from app.config import settings

logger = get_logger(__name__)


def _create_langfuse_client(*, public_key: str, secret_key: str, base_url: str) -> Any:
    from common.langfuse_privacy import create_langfuse_client

    return create_langfuse_client(public_key=public_key, secret_key=secret_key, base_url=base_url)


@dataclass
class TraceHandle:
    trace_id: str | None = None
    observation_id: str | None = None
    _trace: Any | None = None

    def add_event(self, name: str, *, metadata: dict[str, Any] | None = None) -> None:
        if self._trace is None:
            return
        create_event = getattr(self._trace, "create_event", None)
        if callable(create_event):
            try:
                create_event(name=name, metadata=redact_pii(metadata or {}))
                return
            except Exception:
                logger.warning("langfuse_event_failed", event=name)
        event_fn = getattr(self._trace, "event", None)
        if callable(event_fn):
            try:
                event_fn(name=name, metadata=redact_pii(metadata or {}))
            except Exception:
                logger.warning("langfuse_event_failed", event=name)

    def end(self, *, output: Any | None = None, metadata: dict[str, Any] | None = None) -> None:
        if self._trace is None:
            return
        try:
            update_fn = getattr(self._trace, "update", None)
            if (output is not None or metadata) and callable(update_fn):
                update_fn(output=redact_pii(output), metadata=redact_pii(metadata or {}))
            end_fn = getattr(self._trace, "end", None)
            if callable(end_fn):
                end_fn()
        except Exception:
            logger.warning("langfuse_trace_end_failed")

    def context(self) -> dict[str, str]:
        """Return the distributed tracing context safe to send to workers."""
        ctx: dict[str, str] = {}
        if self.trace_id:
            ctx["trace_id"] = self.trace_id
            # Backward-compatible alias for existing dashboards/metadata views.
            ctx["upstream_trace_id"] = self.trace_id
        if self.observation_id:
            ctx["parent_span_id"] = self.observation_id
            ctx["parent_observation_id"] = self.observation_id
        return ctx


class LangfuseTelemetry:
    def __init__(self) -> None:
        self._client: Any | None = None
        self._enabled = bool(
            settings.langfuse_public_key
            and settings.langfuse_secret_key
            and settings.langfuse_url
        )
        if not self._enabled:
            return
        try:
            self._client = _create_langfuse_client(
                public_key=settings.langfuse_public_key,
                secret_key=settings.langfuse_secret_key,
                base_url=settings.langfuse_url,
            )
        except Exception as exc:
            logger.warning("langfuse_init_failed", error=str(exc))
            self._client = None

    @property
    def enabled(self) -> bool:
        return self._client is not None

    @contextmanager
    def start_trace(
        self,
        *,
        name: str,
        user_id: str | None = None,
        session_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        input_payload: Any | None = None,
    ):
        if not self.enabled:
            yield TraceHandle()
            return
        from langfuse import propagate_attributes

        meta = redact_pii(metadata or {})
        baggage_meta = {k: str(v) for k, v in meta.items()}
        trace_obj: Any | None = None
        with propagate_attributes(
            user_id=user_id,
            session_id=session_id,
            metadata=baggage_meta or None,
            trace_name=name,
        ):
            try:
                start_current = getattr(self._client, "start_as_current_observation", None)
                if callable(start_current):
                    cm = start_current(
                        as_type="span",
                        name=name,
                        metadata=meta,
                        input=redact_pii(input_payload),
                    )
                    trace_obj = cm.__enter__()
                else:
                    cm = None
                    trace_obj = self._client.start_observation(
                        name=name,
                        metadata=meta,
                        input=redact_pii(input_payload),
                    )
            except Exception as exc:
                logger.warning("langfuse_trace_start_failed", trace_name=name, error=str(exc))
                cm = None
            handle = TraceHandle(
                trace_id=(str(trace_obj.trace_id) if trace_obj is not None else None),
                observation_id=(str(trace_obj.id) if trace_obj is not None else None),
                _trace=trace_obj,
            )
            try:
                body_exc: BaseException | None = None
                try:
                    yield handle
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
                    handle.end()

    def flush(self) -> None:
        if not self.enabled:
            return
        flush_fn = getattr(self._client, "flush", None)
        if callable(flush_fn):
            try:
                flush_fn()
            except Exception:
                logger.warning("langfuse_flush_failed")

    def create_feedback_score(
        self,
        *,
        trace_id: str,
        value: float,
        comment: str | None = None,
    ) -> None:
        """Attach a numeric user score to an existing Langfuse trace (optional).

        Safe no-op when Langfuse is disabled, ``trace_id`` is empty, or the
        SDK method is unavailable.
        """
        if not self.enabled or not trace_id or not trace_id.strip():
            return
        create_fn = getattr(self._client, "create_score", None)
        if not callable(create_fn):
            return
        try:
            create_fn(
                name="user_feedback",
                value=float(value),
                trace_id=trace_id.strip(),
                comment=redact_pii(comment),
                data_type="NUMERIC",
            )
        except Exception:
            logger.warning(
                "langfuse_feedback_score_failed",
                trace_id=trace_id[:16],
            )


telemetry = LangfuseTelemetry()
