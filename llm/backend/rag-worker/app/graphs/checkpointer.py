"""Plan 017 — Redis-backed LangGraph checkpointer.

This module ships a thin, in-house implementation of
:class:`langgraph.checkpoint.base.BaseCheckpointSaver` instead of the
official ``langgraph-checkpoint-redis`` package. The upstream library
pulls in ``redisvl>=0.15.0`` which in turn requires the RediSearch /
RedisJSON modules — i.e. Redis 8 or Redis Stack. Our compose stack
is pinned to ``redis:7-alpine`` so we implement the same contract on
plain Redis strings / hashes / sorted sets.

The design closely mirrors the upstream :class:`InMemorySaver` two-tier
layout:

* ``cp`` hash per ``(thread_id, ns, checkpoint_id)`` holds the (typed)
  checkpoint, (typed) metadata, and parent checkpoint id.
* ``blob`` hash per ``(thread_id, ns, channel, version)`` holds the
  (typed) channel value. New versions only ever add a blob — prior
  versions are left alone so resumed runs can walk ``channel_versions``
  back to the last snapshot for each channel.
* ``writes`` hash per ``(thread_id, ns, checkpoint_id, task_id, idx)``
  holds intermediate writes emitted during a step.
* ``ids`` sorted set per ``(thread_id, ns)`` orders checkpoint ids
  by timestamp so :meth:`get_tuple` can return "the latest" without
  scanning.

Every put applies :attr:`ttl_sec` via ``EXPIRE`` so the keys age out
after a day of inactivity; a follow-up turn resets the TTL on each
touched key. :meth:`delete_thread` uses ``SCAN`` + ``UNLINK`` to tear
down every key under ``rag:ckpt:{thread_id}:*`` so the chat-api
``DELETE /conversations/{cid}`` hook can short-circuit the TTL.

The companion :class:`DropFieldsSerde` removes the 8 non-serialisable
``RagState`` keys (``embedder / retriever / llm / reranker /
sparse_embedder_factory / prompts / emit_phase / emit_token``) before
delegating to :class:`JsonPlusSerializer`. Those fields are re-injected
fresh on every turn by :func:`app.tasks.query._build_initial_state` —
persisting live HTTP clients / closures into Redis is both impossible
and unsafe across worker restarts.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator, Sequence
from typing import Any

import redis
from common.privacy import redact_pii
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    SerializerProtocol,
    get_checkpoint_id,
    get_checkpoint_metadata,
)
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

# NOTE: ``app.config`` is imported lazily inside :func:`get_checkpointer`
# rather than at module level because ``app.config.Settings`` validates
# ``tenant_id`` against :func:`app.graphs.list_tenants` during its
# ``model_validator``. That validator imports :mod:`app.graphs`, which
# transitively imports *this* module. A top-level ``from app.config
# import settings`` would therefore hit a "partially initialised module"
# at the moment ``Settings()`` first runs. The factory function below is
# invoked only at compile time from each tenant's graph builder, by which
# point ``settings`` is fully bound.

# ---------------------------------------------------------------------------
# Non-serialisable ``RagState`` keys. ``DropFieldsSerde`` strips these from
# every ``dumps_typed`` payload so the checkpoint stays pure-data. They are
# restored on each invoke by :func:`app.tasks.query._build_initial_state`
# merging into the LangGraph-loaded state.
# ---------------------------------------------------------------------------
DROP_FIELDS: frozenset[str] = frozenset(
    {
        "embedder",
        "retriever",
        "llm",
        "reranker",
        "sparse_embedder_factory",
        "prompts",
        "emit_phase",
        "emit_token",
    }
)


class DropFieldsSerde(JsonPlusSerializer):
    """``JsonPlusSerializer`` variant that no-ops on live-provider values.

    LangGraph's checkpointer iterates over every channel in
    ``new_versions`` and calls :meth:`dumps_typed` on each channel's
    value independently. Since :class:`~app.graphs.state.RagState`
    keeps live HTTP clients / closures (``FakeEmbedder``, ``FakeLLM``,
    emit callables, ...) in state so tests can monkey-patch providers,
    those values reach this serializer directly and the default
    ``msgpack`` encoder raises ``TypeError: Type is not msgpack
    serializable: FakeEmbedder``.

    Rather than plumb channel names through ``dumps_typed`` (which
    LangGraph's API doesn't support), we detect "this object isn't
    representable" at serialize time and substitute a placeholder
    payload. :meth:`RedisCheckpointSaver.put` short-circuits channels
    in :data:`DROP_FIELDS` *before* calling ``dumps_typed``, so the
    fallback here is just a defensive belt — genuinely unexpected
    unserialisable objects become "empty" instead of crashing the turn.

    The explicit drop in ``put`` is still required: LangGraph's blob
    storage is keyed on ``(channel, version)``, so writing a dropped
    channel as "empty" would stall resumes that try to rehydrate the
    channel from that blob.
    """

    def dumps_typed(self, obj: Any) -> tuple[str, bytes]:
        if isinstance(obj, dict):
            obj = {k: v for k, v in obj.items() if k not in DROP_FIELDS}
        try:
            return super().dumps_typed(redact_pii(obj))
        except TypeError:
            # Unknown live object — substitute an empty payload so the
            # turn can still complete. See class docstring.
            return ("empty", b"")

    def loads_typed(self, data: tuple[str, bytes]) -> Any:
        # Do not copy legacy raw state into a new turn or a new checkpoint.
        return redact_pii(super().loads_typed(data))


class RedisCheckpointSaver(BaseCheckpointSaver[str]):
    """LangGraph checkpointer backed by a plain Redis (7+) instance.

    Compatible with ``redis:7-alpine`` — does **not** require the
    RediSearch / RedisJSON modules that ``langgraph-checkpoint-redis``
    pulls in via ``redisvl``. Only uses the core data types (HASH,
    ZSET) and SCAN-family commands available in every Redis build.

    The client passed in via ``redis_client`` must be **binary-safe**
    (``decode_responses=False``) — checkpoint blobs are raw bytes
    produced by :meth:`SerializerProtocol.dumps_typed`.
    """

    KEY_PREFIX = b"rag:ckpt"

    def __init__(
        self,
        redis_client: redis.Redis,
        *,
        ttl_sec: int = 86400,
        serde: SerializerProtocol | None = None,
    ) -> None:
        super().__init__(serde=serde or DropFieldsSerde())
        self.redis = redis_client
        self.ttl_sec = int(ttl_sec)

    # ------------------------------------------------------------------
    # Key helpers — all return ``bytes`` so callers don't need to worry
    # about ``decode_responses`` on the underlying client.
    # ------------------------------------------------------------------
    @classmethod
    def _thread_prefix(cls, thread_id: str) -> bytes:
        return cls.KEY_PREFIX + b":" + thread_id.encode()

    @classmethod
    def _thread_glob(cls, thread_id: str) -> bytes:
        return cls._thread_prefix(thread_id) + b":*"

    def _cp_key(self, tid: str, ns: str, cid: str) -> bytes:
        return self._thread_prefix(tid) + f":{ns}:cp:{cid}".encode()

    def _blob_key(self, tid: str, ns: str, channel: str, version: Any) -> bytes:
        return self._thread_prefix(tid) + f":{ns}:blob:{channel}:{version}".encode()

    def _write_key(self, tid: str, ns: str, cid: str, task_id: str, idx: int) -> bytes:
        return self._thread_prefix(tid) + f":{ns}:writes:{cid}:{task_id}:{idx}".encode()

    def _write_glob(self, tid: str, ns: str, cid: str) -> bytes:
        return self._thread_prefix(tid) + f":{ns}:writes:{cid}:*".encode()

    def _ids_key(self, tid: str, ns: str) -> bytes:
        return self._thread_prefix(tid) + f":{ns}:ids".encode()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _expire(self, key: bytes) -> None:
        if self.ttl_sec > 0:
            self.redis.expire(key, self.ttl_sec)

    @staticmethod
    def _decode(value: Any) -> str:
        if isinstance(value, bytes):
            return value.decode()
        return value

    def _load_blobs(
        self, tid: str, ns: str, versions: ChannelVersions
    ) -> dict[str, Any]:
        channel_values: dict[str, Any] = {}
        for ch, ver in versions.items():
            data = self.redis.hgetall(self._blob_key(tid, ns, ch, ver))
            if not data:
                continue
            t = self._decode(data.get(b"t") or data.get("t") or b"")
            d = data.get(b"d") or data.get("d") or b""
            if t == "empty":
                continue
            channel_values[ch] = self.serde.loads_typed((t, d))
        return channel_values

    # ------------------------------------------------------------------
    # BaseCheckpointSaver API
    # ------------------------------------------------------------------
    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        cfg = config["configurable"]
        tid = cfg["thread_id"]
        ns = cfg.get("checkpoint_ns", "")

        cid = get_checkpoint_id(config)
        if cid is None:
            # Latest id from the per-thread ZSET (highest score wins).
            latest = self.redis.zrange(self._ids_key(tid, ns), -1, -1)
            if not latest:
                return None
            cid = self._decode(latest[0])

        data = self.redis.hgetall(self._cp_key(tid, ns, cid))
        if not data:
            return None

        ct = self._decode(data.get(b"ct") or data.get("ct") or b"")
        cd = data.get(b"cd") or data.get("cd") or b""
        mt = self._decode(data.get(b"mt") or data.get("mt") or b"")
        md = data.get(b"md") or data.get("md") or b""
        parent = self._decode(data.get(b"p") or data.get("p") or b"")

        checkpoint_: Checkpoint = self.serde.loads_typed((ct, cd))
        metadata_: CheckpointMetadata = self.serde.loads_typed((mt, md))

        # Rehydrate channel_values from per-version blobs.
        checkpoint_ = {
            **checkpoint_,
            "channel_values": self._load_blobs(
                tid, ns, checkpoint_.get("channel_versions", {}) or {}
            ),
        }

        pending_writes: list[tuple[str, str, Any]] = []
        for wkey in self.redis.scan_iter(match=self._write_glob(tid, ns, cid)):
            wdata = self.redis.hgetall(wkey)
            if not wdata:
                continue
            task_id = self._decode(wdata.get(b"task") or wdata.get("task") or b"")
            channel = self._decode(wdata.get(b"ch") or wdata.get("ch") or b"")
            t = self._decode(wdata.get(b"t") or wdata.get("t") or b"")
            d = wdata.get(b"d") or wdata.get("d") or b""
            pending_writes.append((task_id, channel, self.serde.loads_typed((t, d))))

        parent_config = (
            {
                "configurable": {
                    "thread_id": tid,
                    "checkpoint_ns": ns,
                    "checkpoint_id": parent,
                }
            }
            if parent
            else None
        )

        return CheckpointTuple(
            config={
                "configurable": {
                    "thread_id": tid,
                    "checkpoint_ns": ns,
                    "checkpoint_id": cid,
                }
            },
            checkpoint=checkpoint_,
            metadata=metadata_,
            parent_config=parent_config,
            pending_writes=pending_writes,
        )

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        if config is None or "configurable" not in config:
            # ``list`` without a thread is expensive on a generic Redis
            # without scanning every ``rag:ckpt:*`` key; we only use
            # ``list`` from the cleanup path which always has a thread,
            # so keep the implementation narrow.
            return
        cfg = config["configurable"]
        tid = cfg["thread_id"]
        ns = cfg.get("checkpoint_ns", "")

        ids = self.redis.zrevrange(self._ids_key(tid, ns), 0, -1)
        config_cid = get_checkpoint_id(config)
        before_cid = get_checkpoint_id(before) if before else None

        emitted = 0
        for raw_cid in ids:
            cid = self._decode(raw_cid)
            if config_cid and cid != config_cid:
                continue
            if before_cid and cid >= before_cid:
                continue
            tup = self.get_tuple(
                {
                    "configurable": {
                        "thread_id": tid,
                        "checkpoint_ns": ns,
                        "checkpoint_id": cid,
                    }
                }
            )
            if tup is None:
                continue
            if filter and not all(
                query_value == (tup.metadata or {}).get(query_key)
                for query_key, query_value in filter.items()
            ):
                continue
            yield tup
            emitted += 1
            if limit is not None and emitted >= limit:
                return

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        cfg = config["configurable"]
        tid = cfg["thread_id"]
        ns = cfg.get("checkpoint_ns", "")
        parent_cid = cfg.get("checkpoint_id") or ""

        cp_copy: Checkpoint = {**checkpoint}  # shallow copy
        channel_values: dict[str, Any] = cp_copy.pop("channel_values", {}) or {}

        # Write per-channel blobs for every bumped version. Channels
        # listed in ``DROP_FIELDS`` carry live providers that must not
        # be persisted — we write "empty" so the blob key exists with
        # the right version pointer, but the ``_load_blobs`` reader
        # treats ``empty`` as "skip this channel" and the task layer
        # re-injects the provider fresh on the next turn.
        for ch, ver in new_versions.items():
            if ch in DROP_FIELDS or ch not in channel_values:
                t, d = "empty", b""
            else:
                t, d = self.serde.dumps_typed(channel_values[ch])
            bkey = self._blob_key(tid, ns, ch, ver)
            self.redis.hset(bkey, mapping={b"t": t.encode(), b"d": d})
            self._expire(bkey)

        ct, cd = self.serde.dumps_typed(cp_copy)
        mt, md = self.serde.dumps_typed(get_checkpoint_metadata(config, metadata))
        cid = checkpoint["id"]
        cpkey = self._cp_key(tid, ns, cid)
        self.redis.hset(
            cpkey,
            mapping={
                b"ct": ct.encode(),
                b"cd": cd,
                b"mt": mt.encode(),
                b"md": md,
                b"p": parent_cid.encode(),
            },
        )
        self._expire(cpkey)

        ids_key = self._ids_key(tid, ns)
        self.redis.zadd(ids_key, {cid.encode(): time.time()})
        self._expire(ids_key)

        return {
            "configurable": {
                "thread_id": tid,
                "checkpoint_ns": ns,
                "checkpoint_id": cid,
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        cfg = config["configurable"]
        tid = cfg["thread_id"]
        ns = cfg.get("checkpoint_ns", "")
        cid = cfg["checkpoint_id"]

        for idx, (channel, value) in enumerate(writes):
            resolved_idx = WRITES_IDX_MAP.get(channel, idx)
            wkey = self._write_key(tid, ns, cid, task_id, resolved_idx)
            # Skip if this (task_id, idx) pair is already present with
            # a non-negative idx, mirroring InMemorySaver semantics.
            if resolved_idx >= 0 and self.redis.exists(wkey):
                continue
            t, d = self.serde.dumps_typed(value)
            self.redis.hset(
                wkey,
                mapping={
                    b"task": task_id.encode(),
                    b"ch": channel.encode(),
                    b"t": t.encode(),
                    b"d": d,
                    b"path": task_path.encode(),
                },
            )
            self._expire(wkey)

    def delete_thread(self, thread_id: str) -> None:
        """Drop every checkpoint / blob / write key under ``thread_id``.

        Uses ``SCAN`` + ``UNLINK`` in batches of 100 so large threads
        don't block the Redis server on a single ``DEL``.
        """
        batch: list[bytes] = []
        for key in self.redis.scan_iter(match=self._thread_glob(thread_id), count=256):
            batch.append(key)
            if len(batch) >= 100:
                self.redis.unlink(*batch)
                batch = []
        if batch:
            self.redis.unlink(*batch)

    # ------------------------------------------------------------------
    # Async passthroughs — LangGraph falls back to the sync methods if
    # these are left unimplemented, but providing explicit wrappers is
    # cheaper and mirrors InMemorySaver.
    # ------------------------------------------------------------------
    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return self.get_tuple(config)

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ):
        for item in self.list(config, filter=filter, before=before, limit=limit):
            yield item

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        return self.put(config, checkpoint, metadata, new_versions)

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        return self.put_writes(config, writes, task_id, task_path)

    async def adelete_thread(self, thread_id: str) -> None:
        return self.delete_thread(thread_id)


# ---------------------------------------------------------------------------
# Module-level singleton (one connection pool per worker process).
#
# The three-state model below ("unset / explicit instance / explicit None")
# gives tests a way to compile the tenant graphs **without** any
# checkpointer attached — invaluable for the large existing suite written
# before Plan 017 which invokes graphs with bare state dicts and no
# ``thread_id`` config. Setting ``_checkpointer = _UNSET`` (the default)
# lazily constructs a real Redis-backed saver on first access; calling
# :func:`set_checkpointer` with an explicit instance or ``None`` pins the
# value so tests can either inject a fakeredis saver OR disable the
# checkpointer entirely for legacy-shape assertions.
# ---------------------------------------------------------------------------
_UNSET: Any = object()
_checkpointer: Any = _UNSET
_lock = threading.Lock()


def get_checkpointer() -> RedisCheckpointSaver | None:
    """Return the process-wide :class:`RedisCheckpointSaver` singleton.

    ``None`` is a legitimate return value — callers use it directly as
    the ``checkpointer=`` argument to ``sg.compile``, and LangGraph
    treats ``checkpointer=None`` as "no checkpointing" which is what
    legacy tests expect.
    """
    global _checkpointer
    if _checkpointer is not _UNSET:
        return _checkpointer
    # Lazy import — see the module-level note + the removed top-level
    # ``from app.config import settings``.
    from app.config import settings

    with _lock:
        if _checkpointer is _UNSET:
            client = redis.Redis.from_url(
                settings.redis_checkpoint_url,
                decode_responses=False,
            )
            _checkpointer = RedisCheckpointSaver(
                client,
                ttl_sec=settings.checkpoint_ttl_sec,
            )
    return _checkpointer


def set_checkpointer(saver: RedisCheckpointSaver | None) -> None:
    """Pin the module-level singleton to ``saver`` (``None`` disables).

    Tests call this (almost always from a pytest fixture) together
    with :func:`app.graphs.registry.clear_graph_cache` to force a
    rebuild that picks up the override.
    """
    global _checkpointer
    with _lock:
        _checkpointer = saver


def reset_checkpointer() -> None:
    """Drop the override so the next ``get_checkpointer`` lazily builds one."""
    global _checkpointer
    with _lock:
        _checkpointer = _UNSET
