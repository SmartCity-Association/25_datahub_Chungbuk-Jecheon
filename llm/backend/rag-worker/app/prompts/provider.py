"""로컬/Langfuse 프롬프트 로딩 계층."""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from typing import Any, Protocol

from common.logging import get_logger

from app.prompts.base import PromptBundle, get_prompt_profile, get_prompts
from app.prompts.file_loader import load_file_managed_prompt_fields
from app.prompts.contracts import (
    PromptKey,
    get_active_prompt_keys,
    get_langfuse_managed_prompt_keys,
    is_langfuse_managed_prompt_key,
    langfuse_prompt_name,
    prompt_field_name,
    prompt_text_from_bundle,
)

logger = get_logger(__name__)

_PROMPT_BUNDLE_FIELDS = tuple(field.name for field in fields(PromptBundle))
_DOUBLE_BRACE_VAR_RE = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")
_SINGLE_BRACE_VAR_RE = re.compile(r"(?<!{){([A-Za-z_][A-Za-z0-9_]*)}(?!})")


@dataclass(frozen=True)
class LoadedPrompt:
    """런타임에 선택된 프롬프트 슬롯의 출처 정보."""

    key: PromptKey
    name: str
    source: str
    version: int | str | None = None
    label: str | None = None
    is_fallback: bool = False


@dataclass(frozen=True)
class LoadedPromptBundle(PromptBundle):
    """실행에 사용할 프롬프트 묶음과 추적용 메타데이터."""

    profile_id: str = ""
    source: str = "local"
    label: str | None = None
    loaded_prompts: tuple[LoadedPrompt, ...] = ()
    missing_keys: tuple[str, ...] = ()
    fallback_reason: str | None = None

    def to_metadata(self) -> dict[str, Any]:
        """응답/관측 메타데이터에 넣을 수 있는 JSON 직렬화 값."""
        prompt_names = {item.key.value: item.name for item in self.loaded_prompts}
        prompt_versions = {
            item.key.value: item.version
            for item in self.loaded_prompts
            if item.version is not None
        }
        prompt_sources = {item.key.value: item.source for item in self.loaded_prompts}
        return {
            "prompt_profile_id": self.profile_id,
            "prompt_source": self.source,
            "prompt_label": self.label,
            "prompt_active_keys": [item.key.value for item in self.loaded_prompts],
            "prompt_names": prompt_names,
            "prompt_sources_by_key": prompt_sources,
            "prompt_versions": prompt_versions,
            "prompt_missing_keys": list(self.missing_keys),
            "prompt_fallback_reason": self.fallback_reason,
        }


class PromptProvider(Protocol):
    """tenant/profile 기준으로 실행 프롬프트 묶음을 반환하는 인터페이스."""

    def load_bundle(
        self,
        profile_id: str,
        label: str | None = None,
    ) -> LoadedPromptBundle:
        """실행에 사용할 프롬프트 묶음을 로드한다."""


def _bundle_values(bundle: PromptBundle) -> dict[str, Any]:
    return {name: getattr(bundle, name) for name in _PROMPT_BUNDLE_FIELDS}


def _build_loaded_bundle(
    base_bundle: PromptBundle,
    profile_id: str,
    source: str,
    label: str | None,
    loaded_prompts: list[LoadedPrompt],
    missing_keys: list[str] | None = None,
    fallback_reason: str | None = None,
) -> LoadedPromptBundle:
    return LoadedPromptBundle(
        **_bundle_values(base_bundle),
        profile_id=profile_id,
        source=source,
        label=label,
        loaded_prompts=tuple(loaded_prompts),
        missing_keys=tuple(missing_keys or ()),
        fallback_reason=fallback_reason,
    )


def normalise_langfuse_template(text: str) -> str:
    """Langfuse ``{{var}}`` 문법을 Python ``str.format`` 문법으로 맞춘다."""
    return _DOUBLE_BRACE_VAR_RE.sub(r"{\1}", text)


def to_langfuse_template(text: str) -> str:
    """로컬 ``{var}`` 문법을 Langfuse fallback용 ``{{var}}`` 문법으로 바꾼다."""
    return _SINGLE_BRACE_VAR_RE.sub(r"{{\1}}", text)


class LocalPromptProvider:
    """코드에 등록된 tenant 프롬프트를 그대로 사용하는 provider."""

    def __init__(
        self,
        source: str = "local",
        fallback_reason: str | None = None,
        prompt_prefix: str = "",
    ) -> None:
        self.source = source
        self.fallback_reason = fallback_reason
        self.prompt_prefix = prompt_prefix

    def load_bundle(
        self,
        profile_id: str,
        label: str | None = None,
    ) -> LoadedPromptBundle:
        bundle = get_prompts(profile_id)
        loaded_prompts = [
            LoadedPrompt(
                key=key,
                name=langfuse_prompt_name(
                    profile_id,
                    key,
                    prefix=self.prompt_prefix,
                ),
                source="file",
                label=label,
            )
            for key in get_active_prompt_keys(profile_id)
        ]
        return _build_loaded_bundle(
            bundle,
            profile_id=profile_id,
            source=self.source,
            label=label,
            loaded_prompts=loaded_prompts,
            fallback_reason=self.fallback_reason,
        )


class LangfusePromptProvider:
    """Langfuse에서 label 기준으로 프롬프트를 조회하는 provider."""

    def __init__(
        self,
        base_url: str,
        public_key: str,
        secret_key: str,
        prompt_prefix: str = "",
        cache_ttl_seconds: int | None = 300,
        max_retries: int | None = 2,
        fetch_timeout_seconds: int | None = 10,
        fallback_enabled: bool = True,
        fallback_provider: LocalPromptProvider | None = None,
        client: Any | None = None,
    ) -> None:
        self.base_url = base_url
        self.host = base_url
        self.public_key = public_key
        self.secret_key = secret_key
        self.prompt_prefix = prompt_prefix
        self.cache_ttl_seconds = cache_ttl_seconds
        self.max_retries = max_retries
        self.fetch_timeout_seconds = fetch_timeout_seconds
        self.fallback_enabled = fallback_enabled
        self.fallback_provider = fallback_provider or LocalPromptProvider(
            source="local_fallback",
            prompt_prefix=prompt_prefix,
        )
        self._client = client
        self._client_init_attempted = client is not None

    @classmethod
    def from_settings(cls, settings: Any) -> LangfusePromptProvider:
        """``app.config.settings``에서 Langfuse provider를 만든다."""
        base_url = getattr(settings, "langfuse_url", None)
        if base_url is None:
            base_url = getattr(settings, "langfuse_base_url", "") or getattr(
                settings, "langfuse_host", ""
            )
        return cls(
            base_url=base_url,
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            prompt_prefix=settings.langfuse_prompt_prefix,
            cache_ttl_seconds=settings.langfuse_prompt_cache_ttl_sec,
            max_retries=settings.langfuse_prompt_max_retries,
            fetch_timeout_seconds=settings.langfuse_prompt_fetch_timeout_sec,
            fallback_enabled=settings.langfuse_prompt_fallback_enabled,
        )

    def _ensure_client(self) -> Any:
        if self._client is not None:
            return self._client
        if self._client_init_attempted:
            raise RuntimeError("Langfuse client is not available")
        self._client_init_attempted = True
        if not (self.base_url and self.public_key and self.secret_key):
            raise RuntimeError("Langfuse prompt provider is not configured")
        try:
            from common.langfuse_privacy import create_langfuse_client
        except Exception as exc:
            raise RuntimeError("Langfuse client is not available") from exc

        self._client = create_langfuse_client(
            public_key=self.public_key,
            secret_key=self.secret_key,
            base_url=self.base_url,
        )
        return self._client

    def _fallback_bundle(
        self,
        profile_id: str,
        label: str | None = None,
        reason: str = "prompt_fetch_failed",
        missing_keys: list[str] | None = None,
    ) -> LoadedPromptBundle:
        bundle = self.fallback_provider.load_bundle(profile_id, label=label)
        missing_fallback_keys = [
            key.value
            for key in get_langfuse_managed_prompt_keys(profile_id)
            if not prompt_text_from_bundle(bundle, key).strip()
        ]
        if missing_fallback_keys:
            raise RuntimeError(
                "Langfuse-managed prompt fallback text is not configured: "
                f"{missing_fallback_keys}"
            )
        fallback_missing = missing_keys or [
            key.value for key in get_langfuse_managed_prompt_keys(profile_id)
        ]
        loaded_prompts = [
            LoadedPrompt(
                key=key,
                name=langfuse_prompt_name(
                    profile_id,
                    key,
                    prefix=self.prompt_prefix,
                ),
                source=(
                    "file_fallback"
                    if is_langfuse_managed_prompt_key(key)
                    else "file"
                ),
                label=label,
            )
            for key in get_active_prompt_keys(profile_id)
        ]
        return _build_loaded_bundle(
            bundle,
            profile_id=profile_id,
            source="file_fallback",
            label=label,
            loaded_prompts=loaded_prompts,
            missing_keys=fallback_missing,
            fallback_reason=reason,
        )

    @staticmethod
    def _extract_prompt_text(prompt: Any) -> str:
        raw = getattr(prompt, "prompt", prompt)
        if not isinstance(raw, str):
            raise TypeError(f"Langfuse prompt must be text, got {type(raw).__name__}")
        if not raw.strip():
            raise ValueError("Langfuse returned an empty prompt")
        return normalise_langfuse_template(raw)

    @staticmethod
    def _extract_prompt_version(prompt: Any) -> int | str | None:
        return getattr(prompt, "version", None)

    @staticmethod
    def _is_prompt_fallback(prompt: Any) -> bool:
        return bool(getattr(prompt, "is_fallback", False))

    def _get_prompt(
        self,
        name: str,
        label: str | None,
        fallback_text: str | None = None,
    ) -> Any:
        client = self._ensure_client()
        kwargs = {
            "name": name,
            "label": label,
            "type": "text",
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "max_retries": self.max_retries,
            "fetch_timeout_seconds": self.fetch_timeout_seconds,
        }
        if self.fallback_enabled and fallback_text:
            kwargs["fallback"] = to_langfuse_template(fallback_text)
        return client.get_prompt(**kwargs)

    def load_bundle(
        self,
        profile_id: str,
        label: str | None = None,
    ) -> LoadedPromptBundle:
        profile = get_prompt_profile(profile_id)
        values = _bundle_values(profile)
        values.update(load_file_managed_prompt_fields(profile_id))
        loaded_prompts: list[LoadedPrompt] = []
        missing_keys: list[str] = []
        langfuse_keys = set(get_langfuse_managed_prompt_keys(profile_id))

        try:
            self._ensure_client()
        except Exception as exc:
            if not self.fallback_enabled:
                raise
            logger.warning(
                "langfuse_prompt_client_unavailable",
                profile_id=profile_id,
                error=str(exc),
                error_type=type(exc).__name__,
            )
            return self._fallback_bundle(
                profile_id,
                label=label,
                reason=type(exc).__name__,
            )

        for key in get_active_prompt_keys(profile_id):
            name = langfuse_prompt_name(
                profile_id,
                key,
                prefix=self.prompt_prefix,
            )
            if key not in langfuse_keys:
                loaded_prompts.append(
                    LoadedPrompt(
                        key=key,
                        name=name,
                        source="file",
                        label=label,
                    )
                )
                continue

            try:
                prompt = self._get_prompt(
                    name=name,
                    label=label,
                )
                values[prompt_field_name(key)] = self._extract_prompt_text(prompt)
                is_fallback = self._is_prompt_fallback(prompt)
                if is_fallback:
                    if not self.fallback_enabled:
                        raise RuntimeError(
                            f"Langfuse prompt fallback returned for {name}"
                        )
                    missing_keys.append(key.value)
                loaded_prompts.append(
                    LoadedPrompt(
                        key=key,
                        name=name,
                        source="langfuse",
                        version=self._extract_prompt_version(prompt),
                        label=label,
                        is_fallback=is_fallback,
                    )
                )
            except Exception as exc:
                if not self.fallback_enabled:
                    raise
                logger.warning(
                    "langfuse_prompt_fetch_failed",
                    profile_id=profile_id,
                    prompt_name=name,
                    error=str(exc),
                    error_type=type(exc).__name__,
                )
                return self._fallback_bundle(
                    profile_id,
                    label=label,
                    reason=type(exc).__name__,
                    missing_keys=[key.value],
                )

        if missing_keys:
            logger.warning(
                "langfuse_prompt_bundle_fallback",
                profile_id=profile_id,
                missing_keys=missing_keys,
            )
            return self._fallback_bundle(
                profile_id,
                label=label,
                reason="langfuse_prompt_not_found",
                missing_keys=missing_keys,
            )

        bundle_source = (
            "mixed_langfuse_file"
            if any(item.source == "file" for item in loaded_prompts)
            else "langfuse"
        )
        return LoadedPromptBundle(
            **values,
            profile_id=profile_id,
            source=bundle_source,
            label=label,
            loaded_prompts=tuple(loaded_prompts),
            missing_keys=(),
            fallback_reason=None,
        )

    def prefetch(
        self,
        profile_id: str,
        label: str | None = None,
    ) -> None:
        """Warm the Langfuse SDK cache for active Langfuse-managed prompts."""
        get_prompt_profile(profile_id)
        for key in get_langfuse_managed_prompt_keys(profile_id):
            name = langfuse_prompt_name(
                profile_id,
                key,
                prefix=self.prompt_prefix,
            )
            try:
                self._get_prompt(
                    name=name,
                    label=label,
                )
            except Exception as exc:
                logger.warning(
                    "langfuse_prompt_prefetch_failed",
                    profile_id=profile_id,
                    prompt_name=name,
                    error=str(exc),
                    error_type=type(exc).__name__,
                )
