"""OpenAI-backed provider implementations (Plan 012 D-2).

Built on top of ``langchain-openai`` so we inherit the library's retry
/ timeout wiring and can later plug the same objects into LangGraph
(Plan 014) without refactoring call-sites. Direct ``openai`` SDK is
intentionally avoided to keep a single abstraction layer.
"""

from __future__ import annotations

from collections.abc import Iterator

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from sqlalchemy import text

from app.database import session_scope
from app.providers.base import Message
from app.telemetry import telemetry


class OpenAIEmbedder:
    """Wraps :class:`langchain_openai.OpenAIEmbeddings`."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: int = 120,
        base_url: str | None = None,
    ) -> None:
        self._client = OpenAIEmbeddings(
            api_key=api_key,
            model=model,
            timeout=timeout,
            base_url=base_url,
            # Let the target embedding server tokenize the original text.
            # Otherwise LangChain converts it to OpenAI tiktoken IDs, which
            # are incompatible with self-hosted models such as KURE-v1.
            check_embedding_ctx_length=False,
        )
        self.model = model

    @telemetry.observed(
        "rag_worker.provider.embed_query",
        metadata=lambda self, text: {"input_length": len(text)},
        model=lambda self, text: self.model,
    )
    def embed(self, text: str) -> list[float]:
        return self._client.embed_query(text)


class OpenAIChat:
    """Wraps :class:`langchain_openai.ChatOpenAI` for streaming + one-shot."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout: int = 120,
        base_url: str | None = None,
        temperature: float = 0.0,
    ) -> None:
        self._client = ChatOpenAI(
            api_key=api_key,
            model=model,
            streaming=True,
            timeout=timeout,
            base_url=base_url,
            temperature=temperature,
            max_retries=0,
            model_kwargs={"stream_options": {"include_usage": True}},
        )
        self.model = model

    def _record_token_usage(self, total_tokens: int) -> None:
        with session_scope() as session:
            session.execute(
                text(
                    """
                    INSERT INTO admin.token_usage_events (token_count)
                    VALUES (:token_count)
                    """
                ),
                {"token_count": total_tokens},
            )

    @telemetry.observed(
        "rag_worker.provider.stream_chat",
        metadata=lambda self, messages: {"message_count": len(messages)},
        model=lambda self, messages: self.model,
    )
    def stream_chat(self, messages: list[Message], token_save: bool = False) -> Iterator[str]:
        total_tokens = 0
        try:
            for chunk in self._client.stream(messages):
                content = getattr(chunk, "content", None)

                # Count usage token
                usage_metadata = getattr(chunk, "usage_metadata", None)
                if usage_metadata and isinstance(usage_metadata, dict):
                    total_tokens += usage_metadata.get("total_tokens", 0)

                if content:
                    # LangChain occasionally returns list[dict] for
                    # multimodal models; coerce to plain text.
                    if isinstance(content, str):
                        yield content
                    else:
                        yield str(content)
        finally:
            if token_save and total_tokens > 0:
                self._record_token_usage(total_tokens)

    @telemetry.observed(
        "rag_worker.provider.chat",
        metadata=lambda self, messages: {"message_count": len(messages)},
        model=lambda self, messages: self.model,
    )
    def chat(self, messages: list[Message], token_save: bool = False) -> str:
        total_tokens = 0
        try:
            result = self._client.invoke(messages)
            content = getattr(result, "content", "")
            usage_metadata = getattr(result, "usage_metadata", None)
            if usage_metadata and isinstance(usage_metadata, dict):
                total_tokens = usage_metadata.get("total_tokens", 0)

            return content if isinstance(content, str) else str(content)
        finally:
            if token_save and total_tokens > 0:
                self._record_token_usage(total_tokens)
