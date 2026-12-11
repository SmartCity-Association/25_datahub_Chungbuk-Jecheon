"""Provider protocols (Plan 012 D-1).

Kept deliberately minimal so the RAG pipeline code in
``app.tasks.query`` can be written against pure abstractions and
swap providers at runtime with zero changes.

A message is a plain ``{"role": ..., "content": ...}`` dict — the
same shape the OpenAI chat completions API accepts — so local
sidecars that reimplement that schema slot in without translation.
"""

from __future__ import annotations

from typing import Iterator, Protocol, runtime_checkable

Message = dict[str, str]


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Turns a single piece of text into a dense vector.

    ``embed`` returns the raw vector as a list of floats so downstream
    code (Qdrant client) can forward it without format conversions.
    """

    def embed(self, text: str) -> list[float]: ...


@runtime_checkable
class LLMProvider(Protocol):
    """Chat-completion style LLM with both streaming and one-shot modes.

    Both methods take the same message list. ``stream_chat`` yields
    text chunks as they arrive; ``chat`` returns the full answer in
    one go — handy for the non-streaming ``rag.query`` code path.
    """

    def stream_chat(self, messages: list[Message]) -> Iterator[str]: ...

    def chat(self, messages: list[Message]) -> str: ...
