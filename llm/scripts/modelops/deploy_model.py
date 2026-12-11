#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib import request
from urllib.error import HTTPError, URLError

if os.environ.get("MODELOPS_MLFLOW_CLIENT") == "rest":
    from _mlflow_rest import configure_mlflow, resolve_model
else:
    from _mlflow_utils import configure_mlflow, resolve_model
from _model_status import deployment_lock, now_iso, read_status, status_path, update_model_status


REPO_ROOT = Path(__file__).resolve().parents[2]


DEFAULT_LOAD_TIMEOUTS = {
    "llm": 900,
}
DEFAULT_SMOKE_TIMEOUTS = {
    "llm": 600,
}
SUPPORTED_MODEL_KIND = "llm"
PRODUCTION_ALIAS = "production"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Deploy an MLflow model alias/version to an engine script.")
    parser.add_argument("--name", required=True, help="Registered Model name.")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--alias", help="Alias to deploy. Defaults to production when --version is omitted.")
    target.add_argument("--version", help="Model version to deploy.")
    parser.add_argument("--endpoint", help="Smoke check endpoint base URL. Defaults to localhost:<port>.")
    parser.add_argument("--load-timeout-seconds", type=int)
    parser.add_argument("--smoke-timeout-seconds", type=int)
    parser.add_argument("--status-path")
    parser.add_argument("--status-lock-path")
    parser.add_argument(
        "--promote-alias",
        default=PRODUCTION_ALIAS,
        help=(
            "Alias to update after a successful --version deployment. "
            "Defaults to production. Ignored when --alias is used."
        ),
    )
    parser.add_argument(
        "--no-promote-alias",
        action="store_true",
        help="Deploy an explicit --version without changing any MLflow alias.",
    )
    parser.add_argument("--operator", default=os.environ.get("USER", "unknown"))
    parser.add_argument("--skip-restart", action="store_true", help="Only update status and smoke check.")
    parser.add_argument("--skip-smoke-check", action="store_true")
    parser.add_argument("--skip-artifact-check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--allowed-model-root", help="Restrict web deployment artifacts to this directory.")
    parser.add_argument("--trusted-engine-script", help="Only permit this engine script for web deployment.")
    parser.add_argument("--expected-port", help="Only permit this serving port for web deployment.")
    return parser.parse_args()


def model_endpoint(model: Any, override: str | None) -> str:
    if override:
        return override.rstrip("/")
    if not model.port:
        raise ValueError("No endpoint was provided and model metadata has no port/default_port.")
    return f"http://127.0.0.1:{model.port}/v1"


def post_json(url: str, payload: dict[str, Any], timeout: float = 10.0) -> Any:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def smoke_payload(model_kind: str, served_model_name: str) -> tuple[str, dict[str, Any]]:
    if model_kind == SUPPORTED_MODEL_KIND:
        return (
            "/chat/completions",
            {
                "model": served_model_name,
                "messages": [{"role": "user", "content": "ping"}],
                "temperature": 0,
                "max_tokens": 1,
            },
        )
    raise ValueError(f"Unsupported model_kind={model_kind!r}")


def smoke_check(
    *,
    endpoint: str,
    model_kind: str,
    served_model_name: str,
    timeout_seconds: int,
) -> None:
    path, payload = smoke_payload(model_kind, served_model_name)
    url = f"{endpoint.rstrip('/')}/{path.lstrip('/')}"
    deadline = time.monotonic() + timeout_seconds
    last_error = "not_started"
    while time.monotonic() < deadline:
        try:
            post_json(url, payload, timeout=min(10.0, max(1.0, deadline - time.monotonic())))
            return
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = str(exc)
            time.sleep(2)
    raise TimeoutError(f"Smoke check timed out after {timeout_seconds}s: {last_error}")


def run_engine_restart(model: Any, *, load_timeout_seconds: int) -> None:
    script = Path(model.engine_script)
    if not script.is_absolute():
        script = REPO_ROOT / script
    if not script.is_file():
        raise FileNotFoundError(f"Engine script not found: {script}")
    env = os.environ.copy()
    env["MODEL_NAME"] = model.artifact_path
    env["SERVED_MODEL_NAME"] = model.served_model_name
    if model.port:
        env["PORT"] = str(model.port)
    subprocess.run(
        [str(script), "restart"],
        cwd=str(REPO_ROOT),
        env=env,
        check=True,
        timeout=load_timeout_seconds,
    )


def resolved_artifact_path(model: Any) -> Path:
    path = Path(model.artifact_path).expanduser()
    if path.is_absolute():
        return path
    return REPO_ROOT / path


def validate_deploy_target(
    model: Any,
    *,
    check_artifact: bool,
    allowed_model_root: str | None = None,
    trusted_engine_script: str | None = None,
    expected_port: str | None = None,
) -> tuple[Path, bool]:
    artifact_path = resolved_artifact_path(model)
    artifact_exists = artifact_path.exists()
    if check_artifact and not artifact_exists:
        raise FileNotFoundError(f"Model artifact path does not exist: {artifact_path}")
    if allowed_model_root:
        root = Path(allowed_model_root).expanduser().resolve()
        if not artifact_path.is_dir() or not artifact_path.resolve().is_relative_to(root):
            raise ValueError(f"Model directory must be inside the allowed model root: {root}")
    if trusted_engine_script:
        script = Path(model.engine_script)
        if not script.is_absolute():
            script = REPO_ROOT / script
        if script.resolve() != Path(trusted_engine_script).resolve():
            raise ValueError("Web deployment cannot override the configured engine script")
        if not script.is_file() or not os.access(script, os.X_OK):
            raise ValueError("The trusted engine script must exist and be executable")
    if expected_port and str(model.port) != str(expected_port):
        raise ValueError("Web deployment cannot override the configured serving port")

    return artifact_path, artifact_exists


def set_deploy_tags(client: Any, *, model: Any, status: str, error: str | None = None) -> None:
    client.set_model_version_tag(model.name, model.version, "last_deploy_status", status)
    client.set_model_version_tag(model.name, model.version, "last_deploy_at", datetime.now(timezone.utc).isoformat())
    if error:
        client.set_model_version_tag(model.name, model.version, "last_deploy_error", error)
    if request_id := os.environ.get("MODELOPS_DEPLOYMENT_REQUEST_ID"):
        client.set_model_version_tag(model.name, model.version, "last_deploy_request_id", request_id)


def set_promote_tags(client: Any, *, model: Any, alias: str, operator: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    client.set_model_version_tag(model.name, model.version, "promoted_at", now)
    client.set_model_version_tag(model.name, model.version, "promoted_by", operator)
    client.set_model_version_tag(model.name, model.version, "promoted_alias", alias)


def status_is_deploying_same_target(model_kind: str, model: Any, *, path: str | None) -> bool:
    try:
        data = read_status(status_path(path))
    except Exception:
        return False
    models = data.get("models")
    if not isinstance(models, dict):
        return False
    current = models.get(model_kind)
    if not isinstance(current, dict):
        return False
    return (
        current.get("status") == "deploying"
        and current.get("name") == model.name
        and str(current.get("version")) == str(model.version)
    )


def record_blocked_status_if_needed(
    *,
    model_kind: str,
    model: Any,
    alias: str | None,
    target_was_production_alias: bool,
    error: str,
    load_timeout_seconds: int,
    status_path_arg: str | None,
    status_lock_path_arg: str | None,
) -> None:
    if not target_was_production_alias and not status_is_deploying_same_target(
        model_kind,
        model,
        path=status_path_arg,
    ):
        return
    update_model_status(
        model_kind,
        status="unavailable",
        name=model.name,
        version=model.version,
        alias=alias,
        artifact_path=model.artifact_path,
        deploy_started_at=None,
        deploy_timeout_seconds=load_timeout_seconds,
        last_error=f"deploy blocked: {error}",
        extra={"last_deploy_status": "blocked"},
        path=status_path_arg,
        lock=status_lock_path_arg,
    )


def main() -> None:
    args = parse_args()
    if args.dry_run:
        execute_deploy(args)
    else:
        with deployment_lock(args.status_path):
            execute_deploy(args)


def execute_deploy(args) -> None:
    if not args.alias and not args.version:
        args.alias = PRODUCTION_ALIAS
    if args.version and args.no_promote_alias:
        promote_alias = None
    elif args.version:
        promote_alias = args.promote_alias.strip()
        if not promote_alias:
            raise SystemExit("--promote-alias must not be empty")
    else:
        promote_alias = None
    client = configure_mlflow()
    target = resolve_model(client, args.name, alias=args.alias, version=args.version)
    alias = args.alias if args.alias else None
    status_alias = promote_alias or alias
    model_kind = target.model_kind
    if not model_kind:
        raise SystemExit(f"Model kind is missing for {target.name} v{target.version}")
    if model_kind != SUPPORTED_MODEL_KIND:
        raise SystemExit(
            f"Unsupported model_kind={model_kind!r}. MLflow deployment currently manages only llm models."
        )
    if not target.artifact_path:
        raise SystemExit(f"artifact_path tag is missing for {target.name} v{target.version}")

    load_timeout = args.load_timeout_seconds or DEFAULT_LOAD_TIMEOUTS.get(model_kind, 300)
    smoke_timeout = args.smoke_timeout_seconds or DEFAULT_SMOKE_TIMEOUTS.get(model_kind, 30)
    endpoint = model_endpoint(target, args.endpoint)
    try:
        resolved_artifact, artifact_exists = validate_deploy_target(
            target,
            check_artifact=not args.skip_artifact_check and not args.dry_run,
            allowed_model_root=getattr(args, "allowed_model_root", None),
            trusted_engine_script=getattr(args, "trusted_engine_script", None),
            expected_port=getattr(args, "expected_port", None),
        )
    except Exception as exc:
        error = str(exc)
        set_deploy_tags(client, model=target, status="blocked", error=error)
        record_blocked_status_if_needed(
            model_kind=model_kind,
            model=target,
            alias=status_alias,
            target_was_production_alias=alias == PRODUCTION_ALIAS,
            error=error,
            load_timeout_seconds=load_timeout,
            status_path_arg=args.status_path,
            status_lock_path_arg=args.status_lock_path,
        )
        raise SystemExit(error) from exc

    plan = {
        "name": target.name,
        "version": target.version,
        "alias": alias,
        "promote_alias": promote_alias,
        "model_kind": model_kind,
        "artifact_path": target.artifact_path,
        "resolved_artifact_path": str(resolved_artifact),
        "artifact_exists": artifact_exists,
        "engine_script": target.engine_script,
        "port": target.port,
        "endpoint": endpoint,
        "runtime_profile": target.tags.get("runtime_profile", ""),
        "load_timeout_seconds": load_timeout,
        "smoke_timeout_seconds": smoke_timeout,
    }
    if args.dry_run:
        print(json.dumps({"status": "dry-run", "plan": plan}, ensure_ascii=False, indent=2))
        return

    update_model_status(
        model_kind,
        status="deploying",
        name=target.name,
        version=target.version,
        alias=status_alias,
        artifact_path=target.artifact_path,
        deploy_started_at=now_iso(),
        deploy_timeout_seconds=load_timeout,
        last_error=None,
        extra={"deployment_request_id": os.environ.get("MODELOPS_DEPLOYMENT_REQUEST_ID")},
        path=args.status_path,
        lock=args.status_lock_path,
    )

    engine_ready = False
    alias_committed = not bool(promote_alias)
    try:
        if not args.skip_restart:
            run_engine_restart(target, load_timeout_seconds=load_timeout)
        if not args.skip_smoke_check:
            smoke_check(
                endpoint=endpoint,
                model_kind=model_kind,
                served_model_name=target.served_model_name,
                timeout_seconds=smoke_timeout,
            )
        engine_ready = True
        if promote_alias:
            client.set_registered_model_alias(target.name, promote_alias, target.version)
            alias_committed = True
            set_promote_tags(client, model=target, alias=promote_alias, operator=args.operator)
        update_model_status(
            model_kind,
            status="ready",
            name=target.name,
            version=target.version,
            alias=status_alias,
            artifact_path=target.artifact_path,
            deploy_started_at=None,
            deploy_timeout_seconds=load_timeout,
            last_error=None,
            extra={"deployment_request_id": os.environ.get("MODELOPS_DEPLOYMENT_REQUEST_ID"),
                   "registry_sync_status": "synced"},
            path=args.status_path,
            lock=args.status_lock_path,
        )
        set_deploy_tags(client, model=target, status="ready")
        print(json.dumps({"status": "ready", "plan": plan}, ensure_ascii=False, indent=2))
    except Exception as exc:
        error = str(exc)
        state = "ready" if engine_ready else "unavailable"
        update_model_status(
            model_kind,
            status=state,
            name=target.name,
            version=target.version,
            alias=status_alias,
            artifact_path=target.artifact_path,
            deploy_started_at=None,
            deploy_timeout_seconds=load_timeout,
            last_error=error,
            extra={"deployment_request_id": os.environ.get("MODELOPS_DEPLOYMENT_REQUEST_ID"),
                   "registry_sync_status": "pending" if engine_ready else "failed",
                   "alias": status_alias if alias_committed else None},
            path=args.status_path,
            lock=args.status_lock_path,
        )
        try:
            set_deploy_tags(client, model=target, status=state, error=error)
        except Exception:
            pass  # Keep the local serving outcome even when the registry is unreachable.
        print(json.dumps({"status": state, "error": error, "registry_sync_failed": engine_ready,
                          "plan": plan}, ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
