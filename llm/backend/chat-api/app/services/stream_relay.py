"""Redis Streams based SSE relay (Plan 009).

Implements the SUBSCRIBE-then-dispatch pattern that eliminates the
Pub/Sub race documented as Issue #2 of Plan 001:

* The caller pre-allocates a ``stream_id`` (UUID) and starts a
  :class:`StreamRelay` that ``XREAD BLOCK``s on ``stream:{id}`` *before*
  the rag-worker task is dispatched. Because Redis Streams have a
  backlog, the first ``XADD`` from the worker is always picked up by
  the relay regardless of scheduling order.

* SSE frames carry the entry id (``id: <ms>-<seq>``) so a disconnected
  client can resume from the next entry on reconnect via the
  ``Last-Event-ID`` header (Plan 009 D-3).

* A bounded ``asyncio.Queue`` provides natural backpressure (D-4): a
  slow client makes the fetcher's ``put()`` block, which throttles
  reads from Redis instead of letting chat-api memory grow without
  bound. Heartbeats (``:keepalive``) are emitted every
  ``settings.stream_heartbeat_sec`` so idle proxies do not close the
  connection (D-5).

* The fetcher is decoupled from the writer (D-6): when the writer is
  cancelled because the client went away, the fetcher keeps draining
  the stream until ``done``/``error``/timeout so that the caller's
  ``on_event`` callback has a chance to persist a complete
  ``ChatMessage`` row.

Encoding: chat-api opens its Redis client with ``decode_responses=True``
(see ``app.database``) so XREAD entries arrive as ``dict[str, str]``;
the relay nonetheless tolerates raw ``bytes`` for tests/mocks that
bypass that client.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, NamedTuple

import redis.asyncio as aioredis
from common.logging import get_logger

from app.config import settings

logger = get_logger(__name__)


# ── Constants ───────────────────────────────────────────

# Plan 009 D-3: Streams entry id format. Anything else is replaced with
# ``"0-0"`` so a malformed Last-Event-ID does not crash the route.
_STREAM_ID_RE = re.compile(r"^\d+-\d+$")

# Sentinel queue value indicating the fetcher has finished. Using a
# module-level ``object()`` keeps it cheap and unambiguous (NamedTuples
# can never equal it).
_SENTINEL: Any = object()

# SSE `event:` 라인을 명시해야 하는 이벤트 타입이다.
_NAMED_EVENT_TYPES = ("done", "error")

# `error`는 클라이언트에 전달해야 하지만 스트림 종료 신호는 아니다.
# rag-worker는 실패 이벤트 뒤에 `done`을 보내므로, 여기서 끊으면 DB 저장과
# SSE 클라이언트가 최종 `done` 이벤트를 보지 못한다.
_TERMINAL_TYPES = ("done",)


class StreamEntry(NamedTuple):
    """A single Redis-Streams entry, decoded into Python primitives.

    Attributes:
        id:    Entry id assigned by Redis (e.g. ``"1700000001234-0"``).
        type:  Event type discriminator (``token`` / ``sources`` / ...).
        data:  Decoded JSON payload — may be any JSON-serialisable value
               or ``None`` for ``done``.
    """

    id: str
    type: str
    data: Any


# ── Helpers ─────────────────────────────────────────────


def parse_last_event_id(raw: str | None) -> str:
    """Validate the ``Last-Event-ID`` header and fall back to ``"0-0"``.

    ``"0-0"`` is the documented Streams sentinel meaning "from the
    beginning of the stream"; we use it whenever the header is missing
    or malformed so that resume semantics degrade gracefully into a
    full replay rather than a 4xx (Plan 009 D-3).
    """
    if raw and _STREAM_ID_RE.match(raw):
        return raw
    return "0-0"


def _coerce(value: Any) -> str:
    """Decode bytes → str, leaving str/None untouched.

    chat-api's production Redis client uses ``decode_responses=True`` so
    field values arrive as ``str``, but tests sometimes use a vanilla
    client where they arrive as ``bytes``. This helper makes the relay
    work with either.
    """
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return value


async def publish_event(
    redis: aioredis.Redis,
    stream_key: str,
    event_type: str,
    data: Any = None,
) -> str:
    """``XADD`` a single event with ``MAXLEN ~ N`` trimming.

    Mostly used from tests (``fake_worker_publish``) — the production
    publisher lives in ``rag-worker`` because it is a sync codepath.
    Returns the assigned entry id so callers can build deterministic
    test assertions.
    """
    return await redis.xadd(
        stream_key,
        {"type": event_type, "data": json.dumps(data, ensure_ascii=False)},
        maxlen=settings.stream_maxlen,
        approximate=True,
    )


async def expire_stream(redis: aioredis.Redis, stream_key: str) -> None:
    """Apply the configured TTL to a finished stream key (Plan 009 D-7).

    Both chat-api and rag-worker call this so that a single-side crash
    cannot orphan a key indefinitely. Errors are intentionally allowed
    to propagate — callers wrap in ``contextlib.suppress`` when they
    want a best-effort cleanup.
    """
    await redis.expire(stream_key, settings.stream_ttl_sec)


# ── StreamRelay ─────────────────────────────────────────


class StreamRelay:
    """SSE relay backed by a Redis Stream.

    Lifecycle::

        relay = StreamRelay(redis_client, stream_key="stream:abc",
                            on_event=my_accumulator)
        async for chunk in relay.iter_sse(start_id="0-0"):
            yield chunk          # forward to the HTTP client

    The relay spawns one background task (``_fetch_loop``) that pulls
    entries from Redis and pushes them onto an ``asyncio.Queue``. The
    public generator drains that queue, emitting either a full SSE
    frame or a ``:keepalive`` comment when no entry has arrived within
    ``stream_heartbeat_sec`` seconds (Plan 009 D-5).

    The fetcher is *deliberately* kept alive after ``iter_sse`` exits
    so that, if the client disconnects mid-stream, the ``on_event``
    callback can still finish accumulating tokens for DB persistence
    (Plan 009 D-6). Callers that need the fetcher to be done before
    persisting (the typical case) can ``await relay.wait_drained()``.
    """

    def __init__(
        self,
        redis: aioredis.Redis,
        *,
        stream_key: str,
        on_event: Callable[[StreamEntry], Awaitable[None]] | None = None,
        on_send: Callable[[StreamEntry], None] | None = None,
    ) -> None:
        self._r = redis
        self._key = stream_key
        self._on_event = on_event
        self._on_send = on_send
        self._queue: asyncio.Queue = asyncio.Queue(
            maxsize=settings.stream_queue_maxsize,
        )
        self._fetch_task: asyncio.Task | None = None
        # Set when the fetcher pushes the SENTINEL (or fails). Lets the
        # route handler block on completion without re-introducing the
        # CancelledError it just received.
        self._drained = asyncio.Event()
        # Observability: how the fetch loop ended (for Prometheus SSE labels).
        self._stream_outcome: str = "running"

    @property
    def stream_outcome(self) -> str:
        """Terminal classification from the relay fetch loop (not client disconnect)."""
        return self._stream_outcome

    def set_on_send(self, callback: Callable[[StreamEntry], None] | None) -> None:
        """Install a low-cardinality metrics hook called just before SSE send."""
        self._on_send = callback

    # ── Public API ─────────────────────────────────────

    def start(self, *, start_id: str = "0-0") -> None:
        """Spawn the fetcher task immediately (Plan 009 D-2).

        Routes call this *before* dispatching to rag-worker so the
        SUBSCRIBE-then-dispatch ordering is enforced at code level
        (not just by the Streams backlog). Idempotent — calling more
        than once is a no-op.
        """
        if self._fetch_task is not None:
            return
        loop = asyncio.get_running_loop()
        deadline = loop.time() + settings.stream_timeout_sec
        self._fetch_task = asyncio.create_task(
            self._fetch_loop(start_id=start_id, deadline=deadline),
            name=f"stream_relay.fetch[{self._key}]",
        )

    async def iter_sse(self, *, start_id: str = "0-0") -> AsyncIterator[str]:
        """Async generator yielding SSE frames (and heartbeats).

        Auto-starts the fetcher on first iteration, but routes that
        care about race-freedom should call :meth:`start` explicitly
        before dispatching the worker task so the fetcher exists at a
        well-defined point in the request flow.
        """
        self.start(start_id=start_id)

        try:
            while True:
                try:
                    item = await asyncio.wait_for(
                        self._queue.get(),
                        timeout=settings.stream_heartbeat_sec,
                    )
                except TimeoutError:
                    # No entry within heartbeat window → emit comment
                    # so idle proxies (nginx/ALB/CloudFlare) do not
                    # close the connection (Plan 009 D-5).
                    yield ":keepalive\n\n"
                    continue
                if item is _SENTINEL:
                    return
                if self._on_send is not None:
                    try:
                        self._on_send(item)
                    except Exception:
                        logger.warning(
                            "stream_relay_on_send_failed",
                            stream_key=self._key,
                            entry_id=item.id,
                            entry_type=item.type,
                        )
                yield self._format_sse(item)
        finally:
            # Plan 009 D-6: do NOT cancel the fetcher. If the writer
            # was cancelled (client disconnect) the fetcher keeps
            # draining so the route's on_event callback can persist a
            # complete ChatMessage row before the request scope dies.
            pass

    async def wait_drained(self, *, timeout: float | None = None) -> bool:
        """Block until the fetcher publishes its SENTINEL.

        Returns ``True`` if the fetcher finished within the timeout,
        ``False`` otherwise. ``timeout=None`` (default) waits forever.

        Routes use this from their ``finally`` block to make sure the
        ``on_event`` accumulator has seen ``done`` before they call
        ``_persist_assistant`` on the buffered tokens.
        """
        if self._drained.is_set():
            return True
        if timeout is None:
            await self._drained.wait()
            return True
        try:
            await asyncio.wait_for(self._drained.wait(), timeout=timeout)
            return True
        except TimeoutError:
            return False

    # ── Internals ──────────────────────────────────────

    def _format_sse(self, entry: StreamEntry) -> str:
        """Render a :class:`StreamEntry` into an SSE wire frame.

        The ``id:`` line is *always* present so the client's
        ``EventSource`` automatically tracks ``Last-Event-ID``. The
        ``event:`` line is added only for terminal events because the
        original Plan 005 wire format had no such line and we want to
        preserve compatibility for plain ``data:``-consuming clients
        (Plan 009 D-11).
        """
        if entry.type in _NAMED_EVENT_TYPES:
            event_line = f"event: {entry.type}\n"
        else:
            event_line = ""
        payload = json.dumps(
            {"type": entry.type, "data": entry.data},
            ensure_ascii=False,
        )
        return f"id: {entry.id}\n{event_line}data: {payload}\n\n"

    async def _enqueue(self, entry: StreamEntry) -> None:
        """Push ``entry`` to the queue + invoke the accumulator.

        Two concerns are entwined here on purpose:
        * Backpressure — when the queue is full ``put`` blocks, which
          makes the fetcher pause its XREAD loop.
        * Persistence — ``on_event`` is awaited *after* the queue write
          succeeds so the writer has a chance to deliver the entry
          before the accumulator updates the buffer.

        Errors raised by the user's ``on_event`` are swallowed (with a
        warning log) because we never want a broken accumulator to
        leak into the SSE response — DB persistence failure is bad
        but losing the rest of the stream is worse.
        """
        await self._queue.put(entry)
        if self._on_event is not None:
            try:
                await self._on_event(entry)
            except Exception as exc:
                logger.warning(
                    "stream_relay_on_event_failed",
                    stream_key=self._key,
                    entry_id=entry.id,
                    entry_type=entry.type,
                    error=str(exc),
                )

    async def _fetch_loop(self, *, start_id: str, deadline: float) -> None:
        """XREAD-BLOCK from the stream and feed the queue.

        The loop runs until one of the following terminates it:

        * A ``done`` entry is observed → push remaining buffered entries
          + SENTINEL. ``error`` is forwarded, then the following ``done``
          closes the stream.
        * ``deadline`` is reached → synthesise an
          ``error`` (``"Stream timeout exceeded"``) followed by a
          ``done`` so the assistant row records the failure and the
          client sees a clean termination (Plan 009 D-8).
        * The Redis client raises an unrecoverable error → log it,
          push the SENTINEL so the writer exits cleanly.

        ``last_id`` advances past the highest entry id we have already
        forwarded; this is the same value the client would send in
        ``Last-Event-ID`` on reconnect, which is *exactly* what makes
        Plan 009 D-3 (resume) work without changes here.
        """
        last_id = start_id
        loop = asyncio.get_running_loop()
        try:
            while loop.time() < deadline:
                # ``block`` is the per-call BLOCK timeout (ms). Using a
                # value strictly less than the heartbeat keeps the
                # writer's heartbeat timer accurate — see R2.
                resp = await self._r.xread(
                    {self._key: last_id},
                    count=64,
                    block=settings.stream_block_ms,
                )
                if not resp:
                    # No new entries before BLOCK expired — loop again
                    # so the deadline check fires periodically.
                    continue
                for _stream, entries in resp:
                    for raw_id, fields in entries:
                        entry = _decode_entry(raw_id, fields)
                        await self._enqueue(entry)
                        last_id = entry.id
                        if entry.type in _TERMINAL_TYPES:
                            if entry.type == "error":
                                self._stream_outcome = "error"
                            else:
                                self._stream_outcome = "completed"
                            await self._queue.put(_SENTINEL)
                            return
            # Deadline exceeded without seeing ``done``. Synthesise
            # error+done so the client (and the on_event accumulator)
            # both see a clean termination instead of a hanging
            # connection.
            self._stream_outcome = "timeout"
            now_ms = int(loop.time() * 1000)
            await self._enqueue(
                StreamEntry(id=f"{now_ms}-0", type="error", data="Stream timeout exceeded"),
            )
            await self._enqueue(
                StreamEntry(id=f"{now_ms}-1", type="done", data=None),
            )
            await self._queue.put(_SENTINEL)
        except aioredis.RedisError as exc:
            # Connectivity blip — log and exit; the writer will see the
            # SENTINEL and yield no further events. The HTTP request
            # will simply terminate; there is no good way to surface a
            # mid-stream Redis outage to the client besides ending it.
            logger.warning(
                "stream_relay_redis_error",
                stream_key=self._key,
                error=str(exc),
            )
            self._stream_outcome = "redis_error"
            with contextlib.suppress(asyncio.QueueFull):
                self._queue.put_nowait(_SENTINEL)
        finally:
            self._drained.set()


def _decode_entry(raw_id: Any, fields: dict) -> StreamEntry:
    """Build a :class:`StreamEntry` from a raw XREAD entry.

    Tolerates both ``str`` and ``bytes`` for both keys and values —
    chat-api uses ``decode_responses=True`` (everything is ``str``)
    but tests occasionally publish via a vanilla client where field
    keys arrive as ``bytes``.
    """
    type_field = fields.get("type") or fields.get(b"type")
    data_field = fields.get("data") or fields.get(b"data")
    type_str = _coerce(type_field) or ""
    data_str = _coerce(data_field)
    try:
        data = json.loads(data_str) if data_str is not None else None
    except (TypeError, json.JSONDecodeError):
        data = data_str
    return StreamEntry(id=_coerce(raw_id), type=type_str, data=data)
