"""Streaming response builders for message routes."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

from fastapi.responses import StreamingResponse

from app.metrics import SSE_ROUTE_MESSAGES_STREAM, SseStreamTracker
from app.services.sse_contract import (
    build_retryable_rich_response_error,
    format_sse_frame,
    normalize_rich_response_event,
    parse_sse_payload,
)
from app.services.stream_relay import StreamRelay
from app.telemetry import telemetry

RelayFactory = Callable[[str], StreamRelay]
FinalizeStream = Callable[[StreamRelay, str], Awaitable[None]]
StreamDispatcher = Callable[..., Any]
UuidFactory = Callable[[], UUID]


def build_message_streaming_response(
    conversation_id: UUID,
    content: str,
    question: str,
    *,
    build_relay: RelayFactory,
    dispatch_stream: StreamDispatcher,
    finalize_stream: FinalizeStream,
    request_message_id: UUID | None = None,
    user_role: str | None = None,
    user_id: str | None = None,
    retrieval_options: dict[str, Any] | None = None,
    uuid_factory: UuidFactory = uuid4,
) -> StreamingResponse:
    """:class:`StreamRelay`를 :class:`StreamingResponse`에 연결한다."""
    stream_id = uuid_factory()
    run_id = uuid_factory()
    stream_key = f"stream:{stream_id}"

    relay = build_relay(stream_key)
    worker_question = question

    async def _generator() -> AsyncGenerator[str, None]:
        token_parts: list[str] = []
        tracker = SseStreamTracker(SSE_ROUTE_MESSAGES_STREAM)
        stream_exc: BaseException | None = None
        try:
            set_on_send = getattr(relay, "set_on_send", None)
            if callable(set_on_send):
                set_on_send(tracker.observe_entry)
            relay.start(start_id="0-0")

            with telemetry.start_trace(
                name="chat_api.messages.stream_dispatch",
                user_id=user_id,
                session_id=str(conversation_id),
                metadata={
                    "conversation_id": str(conversation_id),
                    "stream_id": str(stream_id),
                    "run_id": str(run_id),
                },
                input_payload={
                    "question": worker_question,
                    "stream": True,
                },
            ) as trace:
                stream_payload = {
                    "stream_id": str(stream_id),
                    "run_id": str(run_id),
                }
                if trace.trace_id:
                    stream_payload["langfuse_trace_id"] = trace.trace_id
                yield (f"event: stream\ndata: {json.dumps(stream_payload)}\n\n")
                dispatch_stream(
                    question=worker_question,
                    session_id=str(conversation_id),
                    request_message_id=(str(request_message_id) if request_message_id else None),
                    stream_id=str(stream_id),
                    run_id=str(run_id),
                    user_role=user_role,
                    retrieval_options=retrieval_options,
                    trace_context={
                        **trace.context(),
                        "run_id": str(run_id),
                        "stream_id": str(stream_id),
                    },
                )

            try:
                async for chunk in relay.iter_sse(start_id="0-0"):
                    entry_id, payload = parse_sse_payload(chunk)
                    event_type = payload.get("type") if payload is not None else None
                    event_data = payload.get("data") if payload is not None else None

                    if event_type == "rich_response":
                        normalized_rich_response = normalize_rich_response_event(
                            event_data,
                        )
                        if normalized_rich_response is not None:
                            yield format_sse_frame(
                                entry_id,
                                "rich_response",
                                normalized_rich_response,
                            )
                        else:
                            yield format_sse_frame(
                                entry_id,
                                "error",
                                build_retryable_rich_response_error(),
                            )
                        continue
                    if event_type == "token" and isinstance(event_data, str):
                        token_parts.append(event_data)
                    yield chunk
            finally:
                finalize_coro = finalize_stream(relay, stream_key)
                try:
                    await asyncio.shield(finalize_coro)
                except asyncio.CancelledError:
                    raise
        except BaseException as exc:
            stream_exc = exc
            raise
        finally:
            tracker.finish(exc=stream_exc, relay=relay)

    return StreamingResponse(_generator(), media_type="text/event-stream")
