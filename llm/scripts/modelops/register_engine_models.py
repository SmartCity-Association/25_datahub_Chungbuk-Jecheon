#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.error import URLError
from urllib.request import urlopen


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENGINES_DIR = REPO_ROOT / "engines"
DEFAULT_MODEL_ROOT = REPO_ROOT / "models"
DEFAULT_VERSIONS_MANIFEST = REPO_ROOT / "infra" / "modelops" / "model-versions.local.json"
DEFAULT_MODEL_KINDS = ("llm",)
NON_PRODUCTION_ALIASES = ("candidate", "staging", "previous", "failed")
PRODUCTION_ALIAS = "production"
DEPRECATED_REGISTERED_MODEL_TAGS = ("served_model_name", "managed_by")
DEPRECATED_MODEL_VERSION_TAGS = (
    "base_model",
    "served_model_name",
    "vllm_extra_args",
    "version_description",
    "managed_by",
)


@dataclass(frozen=True)
class EngineModel:
    script: str
    registry_name: str
    served_model_name: str
    artifact_path: str
    context_window: str
    port: str
    model_kind: str
    quantization: str = ""
    model_family: str = ""
    base_model: str = ""
    vllm_extra_args: str = ""
    runtime_profile: str = ""
    version_description: str = ""
    version_alias: str = ""
    remote: bool = False


def artifact_reference(model: EngineModel, value: str | None = None) -> Path:
    value = model.artifact_path if value is None else value
    if model.remote:
        path = PurePosixPath(value)
        if not path.is_absolute() or ".." in path.parts or "\\" in value:
            raise ValueError(f"Remote model paths must be absolute GPU-host paths: {value}")
        # Never resolve GPU paths against the registration container's filesystem.
        return Path(str(path))
    return Path(value).expanduser().resolve()


def git_sha() -> str | None:
    if sha := os.environ.get("MLFLOW_REGISTRATION_GIT_SHA"):
        return sha
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def infer_quantization(path: str) -> str:
    lowered = path.lower()
    if "awq" in lowered:
        return "AWQ-4bit" if "4" in lowered else "AWQ"
    if "gptq" in lowered:
        return "GPTQ-4bit" if "4" in lowered else "GPTQ"
    if "int8" in lowered or "8bit" in lowered:
        return "INT8"
    if "fp8" in lowered:
        if "block" in lowered:
            return "FP8-block"
        return "FP8"
    if "gguf" in lowered:
        return "GGUF"
    if "fp16" in lowered or "float16" in lowered:
        return "FP16"
    if "gemma-4-31b-it" in lowered:
        return "FP16"
    return "unknown"


def infer_model_family(path: str, model_kind: str) -> str:
    name = Path(path).name.lower()
    known = ("gemma", "qwen", "llama", "mistral")
    for family in known:
        if family in name:
            return family
    return model_kind


def model_subdir_for_kind(model_kind: str) -> str:
    return model_kind


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Register the LLM vLLM model declared in engines/llm-engine.sh to MLflow."
    )
    parser.add_argument(
        "--engines-dir",
        default=str(DEFAULT_ENGINES_DIR),
        help="Directory containing *-engine.sh files.",
    )
    parser.add_argument(
        "--alias",
        default=os.environ.get("MLFLOW_ENGINE_MODEL_ALIAS", PRODUCTION_ALIAS),
        help=(
            "Alias assigned to the version that matches engines/*-engine.sh serving config. "
            f"Defaults to {PRODUCTION_ALIAS}. Use --no-alias to skip."
        ),
    )
    parser.add_argument(
        "--no-alias",
        action="store_true",
        help="Do not assign any alias during registration.",
    )
    parser.add_argument(
        "--model-root",
        default=os.environ.get("MODEL_ROOT", str(DEFAULT_MODEL_ROOT)),
        help="Root directory containing model kind subdirectories.",
    )
    parser.add_argument(
        "--versions-manifest",
        default=os.environ.get(
            "MLFLOW_MODEL_VERSIONS_MANIFEST",
            str(DEFAULT_VERSIONS_MANIFEST) if DEFAULT_VERSIONS_MANIFEST.exists() else "",
        ),
        help="Optional JSON manifest that registers additional model versions and vLLM options.",
    )
    parser.add_argument(
        "--no-discover-model-versions",
        action="store_true",
        help="Do not auto-register every direct child directory under MODEL_ROOT/llm.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print parsed engine model metadata without contacting MLflow.",
    )
    parser.add_argument("--remote-models", action="store_true",
                        help="Register only explicit manifest GPU paths, without local discovery or alias assignment.")
    parser.add_argument("--allow-missing-artifacts", action="store_true",
                        help="Register references before weights are prepared; deployment still validates the GPU directory.")
    parser.add_argument(
        "--wait-for-mlflow",
        type=int,
        default=0,
        metavar="SECONDS",
        help="Wait for the tracking server health endpoint before registration (default: no wait).",
    )
    parser.add_argument(
        "--fail-on-missing",
        action="store_true",
        help="Fail when an engine model directory does not exist. By default it is skipped.",
    )
    parser.add_argument(
        "--force-new-version",
        action="store_true",
        help="Always create a new MLflow model version even if the same artifact_path exists.",
    )
    parser.add_argument(
        "--keep-non-production-aliases",
        action="store_true",
        help="Do not remove legacy candidate/staging/previous/failed aliases during registration.",
    )
    parser.add_argument(
        "--model-kind",
        action="append",
        choices=DEFAULT_MODEL_KINDS,
        help="Model kind to include. Defaults to llm. Only llm is managed by MLflow.",
    )
    args = parser.parse_args()
    if args.wait_for_mlflow < 0:
        parser.error("--wait-for-mlflow must be non-negative")
    if args.remote_models:
        explicit_manifest = bool(os.environ.get("MLFLOW_MODEL_VERSIONS_MANIFEST")) or any(
            value == "--versions-manifest" or value.startswith("--versions-manifest=") for value in sys.argv[1:]
        )
        explicit_root = bool(os.environ.get("MODEL_ROOT")) or any(
            value == "--model-root" or value.startswith("--model-root=") for value in sys.argv[1:]
        )
        if not args.versions_manifest or not explicit_manifest:
            parser.error("--remote-models requires --versions-manifest")
        if not explicit_root or not PurePosixPath(args.model_root).is_absolute():
            parser.error("--remote-models requires an explicit absolute GPU --model-root")
        args.no_alias = True
        args.no_discover_model_versions = True
        args.keep_non_production_aliases = True
    if args.allow_missing_artifacts:
        args.no_alias = True
    if args.fail_on_missing and (args.remote_models or args.allow_missing_artifacts):
        parser.error("--fail-on-missing cannot be combined with remote/reference-only registration")
    return args


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def wait_for_mlflow(tracking_uri: str, timeout_seconds: int) -> None:
    health_url = f"{tracking_uri.rstrip('/')}/health"
    deadline = time.monotonic() + timeout_seconds
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            with urlopen(health_url, timeout=min(5, remaining)) as response:
                if response.status == 200:
                    log(f"MLflow is healthy: {tracking_uri}")
                    return
        except (URLError, OSError):
            pass
        remaining = deadline - time.monotonic()
        if remaining > 0:
            log(f"Waiting for MLflow: {tracking_uri}")
            time.sleep(min(2, remaining))
    raise SystemExit(f"Timed out waiting for MLflow health endpoint: {health_url}")


def shell_token(value: str) -> str:
    value = value.strip()
    try:
        parts = shlex.split(value, posix=True)
    except ValueError:
        return value.strip("\"'")
    if not parts:
        return ""
    return parts[0]


def expand_vars(value: str, variables: dict[str, str]) -> str:
    pattern = re.compile(r"\$(?P<plain>[A-Za-z_][A-Za-z0-9_]*)|\$\{(?P<braced>[A-Za-z_][A-Za-z0-9_]*)(?::-(?P<default>[^}]*))?\}")

    def repl(match: re.Match[str]) -> str:
        name = match.group("plain") or match.group("braced")
        default = match.group("default")
        if name in variables and variables[name] != "":
            return variables[name]
        env_value = os.environ.get(name)
        if env_value:
            return env_value
        if default is not None:
            return expand_vars(default, variables)
        return ""

    previous = None
    current = value
    for _ in range(10):
        if current == previous:
            break
        previous = current
        current = pattern.sub(repl, current)
    return current


def parse_assignments(text: str) -> dict[str, str]:
    variables: dict[str, str] = {}
    assignment_pattern = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.+)$")
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = assignment_pattern.match(line)
        if not match:
            continue
        name, raw_value = match.groups()
        value = shell_token(raw_value)
        variables[name] = expand_vars(value, variables)
    return variables


def option_value(text: str, option: str, variables: dict[str, str]) -> str:
    pattern = re.compile(rf"{re.escape(option)}(?:=|\s+)(\"[^\"]+\"|'[^']+'|[^\s\\]+)")
    match = pattern.search(text)
    if not match:
        return ""
    return expand_vars(shell_token(match.group(1)), variables)


def infer_model_kind(script: Path) -> str:
    name = script.stem
    if name.endswith("-engine"):
        return name[: -len("-engine")]
    return name


def parse_engine_script(script: Path) -> EngineModel | None:
    text = script.read_text(encoding="utf-8")
    variables = parse_assignments(text)
    artifact_path = variables.get("MODEL_NAME", "")
    served_model_name = variables.get("SERVED_MODEL_NAME") or option_value(
        text,
        "--served-model-name",
        variables,
    )
    context_window = variables.get("MAX_MODEL_LEN") or option_value(
        text,
        "--max-model-len",
        variables,
    )
    port = variables.get("PORT", "")
    quantization = variables.get("MODEL_QUANTIZATION") or infer_quantization(artifact_path)
    vllm_extra_args = variables.get("VLLM_EXTRA_ARGS", "")

    if not artifact_path or not served_model_name:
        return None

    return EngineModel(
        script=str(script.relative_to(REPO_ROOT)),
        registry_name=served_model_name,
        served_model_name=served_model_name,
        artifact_path=str(Path(artifact_path).expanduser()),
        context_window=context_window,
        port=port,
        model_kind=infer_model_kind(script),
        quantization=quantization,
        model_family=infer_model_family(artifact_path, infer_model_kind(script)),
        base_model=Path(artifact_path).name,
        vllm_extra_args=vllm_extra_args,
        runtime_profile="",
        version_alias="",
    )


def discover_engine_models(engines_dir: Path, *, model_kinds: set[str]) -> list[EngineModel]:
    os.environ.setdefault("MODEL_ROOT", str(DEFAULT_MODEL_ROOT))
    models: list[EngineModel] = []
    for script in sorted(engines_dir.glob("*-engine.sh")):
        model = parse_engine_script(script)
        if model and model.model_kind in model_kinds:
            models.append(model)
    return models


def model_with_artifact(model: EngineModel, artifact_path: Path, *, overrides: dict[str, Any] | None = None) -> EngineModel:
    overrides = overrides or {}
    artifact = str(artifact_path.expanduser())
    quantization = str(overrides.get("quantization") or infer_quantization(artifact))
    vllm_extra_args = overrides.get("vllm_extra_args", "")
    if isinstance(vllm_extra_args, list):
        vllm_extra_args = " ".join(shlex.quote(str(item)) for item in vllm_extra_args)
    return replace(
        model,
        artifact_path=artifact,
        quantization=quantization,
        model_family=str(overrides.get("model_family") or infer_model_family(artifact, model.model_kind)),
        base_model=str(overrides.get("base_model") or artifact_path.name),
        vllm_extra_args=str(vllm_extra_args or ""),
        runtime_profile=str(overrides.get("runtime_profile") or ""),
        version_description=str(overrides.get("description") or overrides.get("version_description") or ""),
        version_alias=str(overrides.get("alias") or ""),
    )


def discover_model_version_dirs(kind_dir: Path) -> list[Path]:
    candidates: list[Path] = []
    for child in sorted(path for path in kind_dir.iterdir() if path.is_dir()):
        child_dirs = sorted(path for path in child.iterdir() if path.is_dir())
        child_files = [path for path in child.iterdir() if path.is_file()]
        if child_files or not child_dirs:
            candidates.append(child)
        for grandchild in child_dirs:
            if grandchild.is_dir():
                candidates.append(grandchild)
    return candidates


def discover_model_versions(models: list[EngineModel], *, model_root: Path) -> list[EngineModel]:
    expanded: list[EngineModel] = []
    for model in models:
        kind_dir = model_root / model_subdir_for_kind(model.model_kind)
        if not kind_dir.is_dir():
            expanded.append(model)
            continue
        children = discover_model_version_dirs(kind_dir)
        if not children:
            expanded.append(model)
            continue
        for child in children:
            expanded.append(model_with_artifact(model, child))
    return expanded


def load_json_manifest(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        versions = data.get("versions") or data.get("models") or []
        if isinstance(versions, list):
            return [item for item in versions if isinstance(item, dict)]
    raise ValueError(f"Unsupported model versions manifest schema: {path}")


def manifest_model_versions(
    base_models: list[EngineModel],
    *,
    manifest_path: Path,
) -> list[EngineModel]:
    by_kind = {model.model_kind: model for model in base_models}
    by_name = {model.registry_name: model for model in base_models}
    manifest_models: list[EngineModel] = []
    for item in load_json_manifest(manifest_path):
        model_key = str(item.get("registered_model_name") or item.get("model_name") or "")
        model_kind = str(item.get("model_kind") or "")
        base = by_name.get(model_key) or by_kind.get(model_kind)
        if base is None:
            raise ValueError(f"Manifest entry does not match a registered model: {item}")
        raw_path = str(item.get("artifact_path") or item.get("model_path") or base.artifact_path)
        artifact = Path(expand_vars(raw_path, {})).expanduser()
        overrides = {
            "quantization": item.get("quantization"),
            "model_family": item.get("model_family"),
            "base_model": (
                item.get("model_name")
                if item.get("registered_model_name")
                else item.get("base_model")
            ),
            "vllm_extra_args": item.get("vllm_extra_args") or item.get("vllm_args"),
            "runtime_profile": item.get("runtime_profile"),
            "description": item.get("description"),
            "alias": item.get("alias") or item.get("version_alias"),
        }
        manifest_models.append(replace(
            model_with_artifact(base, artifact, overrides=overrides),
            script=str(item.get("engine_script") or base.script),
            port=str(item.get("port") or base.port),
            served_model_name=str(item.get("served_model_name") or base.served_model_name),
            context_window=str(item.get("context_window") or base.context_window),
        ))
    return manifest_models


def dedupe_models(models: list[EngineModel]) -> list[EngineModel]:
    seen: set[tuple[str, str, str, str, str]] = set()
    deduped: list[EngineModel] = []
    for model in models:
        key = (
            model.registry_name,
            str(Path(model.artifact_path).expanduser()),
            model.vllm_extra_args,
            model.runtime_profile,
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(model)
    return deduped


def public_result(result: dict[str, Any]) -> dict[str, Any]:
    hidden = {
        "base_model",
        "served_model_name",
        "vllm_extra_args",
        "version_description",
    }
    public = {key: value for key, value in result.items() if key not in hidden}
    model_name = result.get("model_name") or result.get("base_model")
    if model_name:
        public["model_name"] = model_name
    return public


def is_base_model_version(model: EngineModel) -> bool:
    return not model.runtime_profile


def is_serving_model(model: EngineModel, base_models: list[EngineModel]) -> bool:
    for base in base_models:
        if base.registry_name != model.registry_name:
            continue
        try:
            same_artifact = artifact_reference(base) == artifact_reference(model)
        except OSError:
            same_artifact = Path(base.artifact_path).expanduser() == Path(model.artifact_path).expanduser()
        if not same_artifact:
            continue
        return (
            model.runtime_profile == base.runtime_profile
            and model.vllm_extra_args == base.vllm_extra_args
        )
    return False


def find_serving_version_for_alias(client: Any, base: EngineModel) -> str | None:
    if base.runtime_profile:
        return None
    version = find_existing_version(client, base)
    if not version:
        return None

    from _mlflow_utils import model_version_tags

    tags = model_version_tags(client, client.get_model_version(base.registry_name, version))
    if tags.get("runtime_profile", ""):
        return None
    return version


def pick_serving_candidate(candidates: list[EngineModel], base: EngineModel) -> EngineModel | None:
    for model in candidates:
        if is_base_model_version(model) and is_serving_model(model, [base]):
            return model
    return None


def assign_production_aliases(
    client: Any,
    base_models: list[EngineModel],
    *,
    alias: str,
) -> list[dict[str, Any]]:
    assignments: list[dict[str, Any]] = []
    for base in base_models:
        aliases = client.get_registered_model(base.registry_name).aliases or {}
        if alias in aliases:
            version = str(aliases[alias])
            log(f"Keeping {base.registry_name}@{alias} -> v{version}")
            assignments.append({"registry_name": base.registry_name, "version": version, "alias": alias, "status": "alias_preserved"})
            continue
        version = find_serving_version_for_alias(client, base)
        if not version:
            log(f"No base-model version to assign {alias} for {base.registry_name}")
            continue
        client.set_registered_model_alias(base.registry_name, alias, version)
        log(f"Assigned {base.registry_name}@{alias} -> v{version}")
        assignments.append(
            {
                "registry_name": base.registry_name,
                "artifact_path": base.artifact_path,
                "version": version,
                "alias": alias,
                "status": "alias_assigned",
            }
        )
    return assignments


def annotate_production_aliases(
    results: list[dict[str, Any]],
    base_models: list[EngineModel],
    *,
    alias: str,
) -> None:
    candidates = [
        EngineModel(
            script=result["script"],
            registry_name=result["registry_name"],
            served_model_name=result["served_model_name"],
            artifact_path=result["artifact_path"],
            context_window=result.get("context_window", ""),
            port=result.get("port", ""),
            model_kind=result.get("model_kind", ""),
            quantization=result.get("quantization", ""),
            model_family=result.get("model_family", ""),
            base_model=result.get("base_model", ""),
            vllm_extra_args=result.get("vllm_extra_args", ""),
            runtime_profile=result.get("runtime_profile", ""),
            version_description=result.get("version_description", ""),
            version_alias=result.get("version_alias", ""),
        )
        for result in results
        if result.get("status") not in {"missing", "registered_model_only"}
    ]
    for base in base_models:
        chosen = pick_serving_candidate(candidates, base)
        if chosen is None:
            continue
        for result in results:
            if (
                result.get("registry_name") == chosen.registry_name
                and result.get("artifact_path") == chosen.artifact_path
                and result.get("runtime_profile", "") == chosen.runtime_profile
                and result.get("vllm_extra_args", "") == chosen.vllm_extra_args
            ):
                result["alias"] = alias
                if result.get("status") == "dry-run":
                    result["status"] = "dry-run-alias"
                break


def find_existing_version(client: Any, model: EngineModel) -> str | None:
    try:
        versions = client.search_model_versions(f"name = '{model.registry_name}'")
    except Exception:
        return None

    from _mlflow_utils import model_version_tags

    target = str(artifact_reference(model))
    target_quantization = model.quantization or infer_quantization(target)
    for version in versions:
        if str(getattr(version, "current_stage", "")).lower() == "deleted_internal":
            continue
        tags = model_version_tags(client, version)
        artifact_path = tags.get("artifact_path", "")
        try:
            matches = bool(artifact_path) and str(artifact_reference(model, artifact_path)) == target
        except ValueError:
            matches = False
        if not matches:
            continue
        tag_quantization = tags.get("quantization", "")
        if not tag_quantization:
            return str(version.version)
        tag_runtime_profile = tags.get("runtime_profile", "")
        if (model.runtime_profile or tag_runtime_profile) and tag_runtime_profile != model.runtime_profile:
            continue
        if tag_quantization == target_quantization:
            return str(version.version)
    return None


def set_registered_model_tags(client: Any, model: EngineModel) -> None:
    for key in DEPRECATED_REGISTERED_MODEL_TAGS:
        try:
            client.delete_registered_model_tag(model.registry_name, key)
        except Exception:
            continue
    tags = {
        "context_window": model.context_window,
        "default_port": model.port,
        "model_kind": model.model_kind,
        "engine_script": model.script,
        "git_sha": git_sha(),
    }
    for key, value in tags.items():
        if value is None or value == "":
            continue
        client.set_registered_model_tag(model.registry_name, key, str(value))


def cleanup_non_production_aliases(client: Any, model_names: set[str]) -> None:
    for name in sorted(model_names):
        for alias in NON_PRODUCTION_ALIASES:
            try:
                client.delete_registered_model_alias(name, alias)
                log(f"Deleted legacy alias {name}@{alias}")
            except Exception:
                continue


def model_version_tags_for(model: EngineModel, *, artifact_path: Path, source_uri: str) -> dict[str, Any]:
    quantization = model.quantization or infer_quantization(str(artifact_path))
    return {
        "artifact_path": str(artifact_path),
        "context_window": model.context_window,
        "model_kind": model.model_kind,
        "model_version_source": source_uri,
        "quantization": quantization,
        "model_family": model.model_family or infer_model_family(str(artifact_path), model.model_kind),
        "model_name": model.base_model or artifact_path.name,
        "runtime_profile": model.runtime_profile,
        "registered_at": now_iso(),
        "git_sha": git_sha(),
        "artifact_validation": "gpu-host-required" if model.remote else "deployment-required",
    }


def cleanup_deprecated_model_version_tags(client: Any, *, name: str, version: str) -> None:
    for key in DEPRECATED_MODEL_VERSION_TAGS:
        try:
            client.delete_model_version_tag(name, version, key)
        except Exception:
            continue


def register_model(
    model: EngineModel,
    *,
    alias: str,
    force_new_version: bool,
) -> dict[str, Any]:
    from _mlflow_utils import (
        configure_mlflow,
        ensure_registered_model,
        log_registry_ref_artifact,
        set_model_version_tags,
    )

    log(f"Registering {model.registry_name}: {model.artifact_path}")
    client = configure_mlflow()
    ensure_registered_model(client, model.registry_name)
    if alias == PRODUCTION_ALIAS:
        aliases = client.get_registered_model(model.registry_name).aliases or {}
        if alias in aliases:
            # Registration must not undo an operating version selected by a
            # successful deployment, even if a manifest declares production.
            alias = ""
    set_registered_model_tags(client, model)
    artifact_path = artifact_reference(model)

    if not force_new_version:
        existing_version = find_existing_version(client, model)
        if existing_version:
            existing_version_details = client.get_model_version(
                model.registry_name,
                existing_version,
            )
            cleanup_deprecated_model_version_tags(
                client,
                name=model.registry_name,
                version=existing_version,
            )
            set_model_version_tags(
                client,
                name=model.registry_name,
                version=existing_version,
                tags=model_version_tags_for(
                    model,
                    artifact_path=artifact_path,
                    source_uri=existing_version_details.source or "",
                ),
            )
            if alias:
                client.set_registered_model_alias(
                    model.registry_name,
                    alias,
                    existing_version,
                )
            return {
                **asdict(model),
                "version": existing_version,
                "alias": alias,
                "status": "reused",
            }

    source_uri, run_id = log_registry_ref_artifact(
        artifact_path=artifact_path,
        served_model_name=model.served_model_name,
    )
    model_version = client.create_model_version(
        name=model.registry_name,
        source=source_uri,
        run_id=run_id,
        description=f"Registered from {model.script}",
    )

    set_model_version_tags(
        client,
        name=model.registry_name,
        version=model_version.version,
        tags=model_version_tags_for(
            model,
            artifact_path=artifact_path,
            source_uri=source_uri,
        ),
    )
    cleanup_deprecated_model_version_tags(
        client,
        name=model.registry_name,
        version=model_version.version,
    )
    if alias:
        client.set_registered_model_alias(model.registry_name, alias, model_version.version)

    return {
        **asdict(model),
        "version": model_version.version,
        "alias": alias,
        "status": "registered",
    }


def main() -> None:
    args = parse_args()
    engines_dir = Path(args.engines_dir).expanduser().resolve()
    if not engines_dir.is_dir():
        raise SystemExit(f"Engines directory not found: {engines_dir}")

    model_kinds = set(args.model_kind or DEFAULT_MODEL_KINDS)
    root = args.model_root if args.remote_models else str(Path(args.model_root).expanduser().resolve())
    os.environ["MODEL_ROOT"] = root
    base_models = discover_engine_models(engines_dir, model_kinds=model_kinds)

    models = base_models
    if not args.no_discover_model_versions:
        models = discover_model_versions(
            base_models,
            model_root=Path(args.model_root).expanduser().resolve(),
        )
    if args.versions_manifest:
        manifest_path = Path(args.versions_manifest).expanduser().resolve()
        if not manifest_path.is_file():
            raise SystemExit(f"Model versions manifest not found: {manifest_path}")
        declared_models = manifest_model_versions(base_models, manifest_path=manifest_path)
        models = ([replace(model, remote=True) for model in declared_models]
                  if args.remote_models else [*declared_models, *models])
    models = dedupe_models(models)
    registration_alias = "" if args.no_alias else args.alias
    results: list[dict[str, Any]] = []

    if args.wait_for_mlflow and not args.dry_run:
        from _mlflow_utils import DEFAULT_TRACKING_URI

        wait_for_mlflow(
            os.environ.get("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI),
            args.wait_for_mlflow,
        )

    if args.dry_run and not args.keep_non_production_aliases:
        for model_name in sorted({model.registry_name for model in base_models}):
            log(f"Would delete legacy aliases for {model_name}: {', '.join(NON_PRODUCTION_ALIASES)}")
    elif not args.keep_non_production_aliases:
        from _mlflow_utils import configure_mlflow

        cleanup_non_production_aliases(
            configure_mlflow(),
            {model.registry_name for model in base_models},
        )

    for model in models:
        model_alias = "" if args.no_alias else model.version_alias
        artifact_path = artifact_reference(model)
        if not model.remote and not artifact_path.is_dir() and not args.allow_missing_artifacts:
            result = {
                **asdict(model),
                "alias": model_alias,
                "status": "missing",
                "message": f"Model directory not found: {artifact_path}",
            }
            results.append(result)
            if args.fail_on_missing:
                log(f"Failing {model.registry_name}: {result['message']}")
                raise SystemExit(json.dumps(result, ensure_ascii=False, indent=2))
            if not args.dry_run:
                log(f"Creating registered model only for {model.registry_name}: {result['message']}")
                from _mlflow_utils import configure_mlflow, ensure_registered_model

                client = configure_mlflow()
                ensure_registered_model(client, model.registry_name)
                set_registered_model_tags(client, model)
                result["status"] = "registered_model_only"
            else:
                log(f"Would create registered model only for {model.registry_name}: {result['message']}")
            continue

        if args.dry_run:
            log(f"Would register {model.registry_name}: {model.artifact_path}")
            results.append(
                {
                    **asdict(model),
                    "alias": model_alias,
                    "model_version_source": "runs:/<run-id>/model-ref/artifact.json",
                    "quantization": model.quantization or infer_quantization(model.artifact_path),
                    "model_family": model.model_family or infer_model_family(model.artifact_path, model.model_kind),
                    "base_model": model.base_model or Path(model.artifact_path).name,
                    "vllm_extra_args": model.vllm_extra_args,
                    "runtime_profile": model.runtime_profile,
                    "status": "dry-run",
                }
            )
            continue

        results.append(
            register_model(
                model,
                alias=model_alias,
                force_new_version=args.force_new_version,
            )
        )

    if registration_alias:
        if args.dry_run:
            annotate_production_aliases(results, base_models, alias=registration_alias)
        else:
            from _mlflow_utils import configure_mlflow

            alias_results = assign_production_aliases(
                configure_mlflow(),
                base_models,
                alias=registration_alias,
            )
            for assignment in alias_results:
                for result in results:
                    if result.get("version") == assignment["version"] and result.get("registry_name") == assignment["registry_name"]:
                        result["alias"] = assignment["alias"]
                        break
                else:
                    results.append(assignment)

    print(json.dumps([public_result(result) for result in results], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
