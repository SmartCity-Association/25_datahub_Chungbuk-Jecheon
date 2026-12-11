from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import mlflow
from mlflow.entities.model_registry import ModelVersion
from mlflow.exceptions import MlflowException
from mlflow.tracking import MlflowClient

from _mlflow_model import ResolvedModel as ResolvedModel


DEFAULT_MODEL_NAME = "llm-model"
DEFAULT_TRACKING_URI = "http://localhost:15000"
REGISTRY_REF_ARTIFACT_PATH = "model-ref"
REGISTRY_REF_FILENAME = "artifact.json"


def configure_mlflow() -> MlflowClient:
    """Configure MLflow from env and return a registry client."""
    mlflow.set_tracking_uri(os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI))
    return MlflowClient()


def ensure_registered_model(client: MlflowClient, name: str) -> None:
    try:
        client.get_registered_model(name)
    except MlflowException:
        client.create_registered_model(name)


def registered_model_tags(client: MlflowClient, name: str) -> dict[str, str]:
    model = client.get_registered_model(name)
    return dict(model.tags or {})


def get_model_version(
    client: MlflowClient,
    name: str,
    *,
    version: str | int | None = None,
    alias: str | None = None,
) -> ModelVersion:
    if alias:
        return client.get_model_version_by_alias(name, alias)
    if version is None:
        raise ValueError("Either version or alias is required")
    return client.get_model_version(name, str(version))


def model_version_tags(client: MlflowClient, mv: ModelVersion) -> dict[str, str]:
    details = client.get_model_version(mv.name, mv.version)
    return dict(details.tags or {})


def resolve_model(
    client: MlflowClient,
    name: str,
    *,
    version: str | int | None = None,
    alias: str | None = None,
) -> ResolvedModel:
    mv = get_model_version(client, name, version=version, alias=alias)
    tags = model_version_tags(client, mv)
    rm_tags = registered_model_tags(client, name)
    return ResolvedModel(
        name=name,
        version=str(mv.version),
        alias=alias,
        source=mv.source,
        tags=tags,
        registered_model_tags=rm_tags,
    )


def model_version_artifact_path(client: MlflowClient, mv: ModelVersion) -> str:
    tags = model_version_tags(client, mv)
    tagged_path = tags.get("artifact_path")
    if tagged_path:
        return tagged_path

    source = mv.source or ""
    parsed = urlparse(source)
    if parsed.scheme == "file":
        return unquote(parsed.path)
    if parsed.scheme == "":
        return source
    raise ValueError(
        f"Model version {mv.name} v{mv.version} does not have a local artifact_path tag "
        f"and source is not a local file URI: {source}"
    )


def path_to_source_uri(path: Path) -> str:
    return path.resolve().as_uri()


def registry_source_uri(run_id: str) -> str:
    return f"runs:/{run_id}/{REGISTRY_REF_ARTIFACT_PATH}/{REGISTRY_REF_FILENAME}"


def log_registry_ref_artifact(
    *,
    artifact_path: Path,
    served_model_name: str,
) -> tuple[str, str]:
    """Log a small model reference artifact and return its runs URI and run ID."""
    with tempfile.TemporaryDirectory(prefix="mlflow-registry-ref-") as tmp:
        ref_file = write_registry_ref_artifact(
            Path(tmp),
            artifact_path=artifact_path,
            served_model_name=served_model_name,
        )
        with mlflow.start_run(run_name=f"registry-ref-{served_model_name}") as run:
            mlflow.log_artifact(str(ref_file), artifact_path=REGISTRY_REF_ARTIFACT_PATH)
            run_id = run.info.run_id
    return registry_source_uri(run_id), run_id


def write_registry_ref_artifact(
    tmp_dir: Path,
    *,
    artifact_path: Path,
    served_model_name: str,
) -> Path:
    ref_file = tmp_dir / REGISTRY_REF_FILENAME
    ref_file.write_text(
        json.dumps(
            {
                "artifact_path": str(artifact_path),
                "served_model_name": served_model_name,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return ref_file


def set_model_version_tags(
    client: MlflowClient,
    *,
    name: str,
    version: str,
    tags: dict[str, Any],
) -> None:
    for key, value in tags.items():
        if value is None:
            continue
        client.set_model_version_tag(name, version, key, str(value))
