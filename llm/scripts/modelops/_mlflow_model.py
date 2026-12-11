"""Registry metadata shared by the SDK and dependency-free deployment client."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResolvedModel:
    name: str
    version: str
    alias: str | None
    source: str | None
    tags: dict[str, str]
    registered_model_tags: dict[str, str]

    @property
    def model_kind(self) -> str:
        return self.tags.get("model_kind") or self.registered_model_tags.get(
            "model_kind", ""
        )

    @property
    def artifact_path(self) -> str:
        return self.tags.get("artifact_path") or ""

    @property
    def served_model_name(self) -> str:
        return (
            self.tags.get("served_model_name")
            or self.registered_model_tags.get("served_model_name")
            or self.name
        )

    @property
    def engine_script(self) -> str:
        return (
            self.tags.get("override_engine_script")
            or self.registered_model_tags.get("engine_script")
            or self.tags.get("engine_script", "")
        )

    @property
    def port(self) -> str:
        return (
            self.tags.get("override_port")
            or self.registered_model_tags.get("default_port")
            or self.registered_model_tags.get("port")
            or self.tags.get("port", "")
        )
