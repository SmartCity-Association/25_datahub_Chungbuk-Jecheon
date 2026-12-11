#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from typing import Any

from _mlflow_utils import configure_mlflow, resolve_model
from _model_status import deployment_lock, now_iso, update_model_status
from deploy_model import (
    DEFAULT_LOAD_TIMEOUTS,
    DEFAULT_SMOKE_TIMEOUTS,
    SUPPORTED_MODEL_KIND,
    model_endpoint,
    resolved_artifact_path,
    run_engine_restart,
    smoke_check,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rollback an MLflow model to an explicit version.")
    parser.add_argument("--name", required=True, help="Registered Model name.")
    parser.add_argument("--version", required=True, help="Explicit rollback target version.")
    parser.add_argument("--endpoint", help="Smoke check endpoint base URL. Defaults to localhost:<port>.")
    parser.add_argument("--load-timeout-seconds", type=int)
    parser.add_argument("--smoke-timeout-seconds", type=int)
    parser.add_argument("--status-path")
    parser.add_argument("--status-lock-path")
    parser.add_argument("--reason", default="rollback_requested")
    parser.add_argument("--operator", default=os.environ.get("USER", "unknown"))
    parser.add_argument("--skip-restart", action="store_true")
    parser.add_argument("--skip-smoke-check", action="store_true")
    parser.add_argument("--skip-artifact-check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def version_list(client: Any, name: str) -> list[str]:
    versions = client.search_model_versions(f"name = '{name}'")
    return sorted([str(version.version) for version in versions], key=lambda item: int(item) if item.isdigit() else item)


def set_rollback_tags(
    client: Any,
    *,
    name: str,
    target_version: str,
    current_version: str | None,
    operator: str,
    reason: str,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    client.set_model_version_tag(name, target_version, "rollback_at", now)
    client.set_model_version_tag(name, target_version, "rollback_by", operator)
    if current_version and current_version != target_version:
        client.set_model_version_tag(name, target_version, "rollback_from", current_version)
        client.set_model_version_tag(name, current_version, "failed_at", now)
        client.set_model_version_tag(name, current_version, "failed_reason", reason)
        client.set_model_version_tag(name, current_version, "rollback_to", target_version)


def main() -> None:
    args = parse_args()
    if args.dry_run:
        execute_rollback(args)
    else:
        with deployment_lock(args.status_path):
            execute_rollback(args)


def execute_rollback(args) -> None:
    client = configure_mlflow()
    try:
        current = resolve_model(client, args.name, alias="production")
    except Exception:
        current = None

    try:
        target = resolve_model(client, args.name, version=args.version)
    except Exception as exc:
        available = version_list(client, args.name)
        raise SystemExit(
            json.dumps(
                {
                    "status": "failed",
                    "error": "rollback version not found",
                    "detail": str(exc),
                    "available_versions": available,
                    "example": f"scripts/modelops/rollback_model.py --name {args.name} --version <VERSION>",
                },
                ensure_ascii=False,
                indent=2,
            )
        ) from exc

    model_kind = target.model_kind
    if model_kind != SUPPORTED_MODEL_KIND:
        raise SystemExit(
            f"Unsupported model_kind={model_kind!r}. MLflow rollback currently manages only llm models."
        )
    load_timeout = args.load_timeout_seconds or DEFAULT_LOAD_TIMEOUTS.get(model_kind, 300)
    smoke_timeout = args.smoke_timeout_seconds or DEFAULT_SMOKE_TIMEOUTS.get(model_kind, 30)
    endpoint = model_endpoint(target, args.endpoint)
    artifact_path = resolved_artifact_path(target)
    artifact_exists = artifact_path.exists()
    if not args.dry_run and not args.skip_artifact_check and not artifact_exists:
        raise SystemExit(f"Model artifact path does not exist: {artifact_path}")

    plan = {
        "name": target.name,
        "target_version": target.version,
        "current_production_version": current.version if current else None,
        "model_kind": model_kind,
        "artifact_path": target.artifact_path,
        "resolved_artifact_path": str(artifact_path),
        "artifact_exists": artifact_exists,
        "engine_script": target.engine_script,
        "endpoint": endpoint,
    }

    if args.dry_run:
        print(json.dumps({"status": "dry-run", "plan": plan}, ensure_ascii=False, indent=2))
        return

    update_model_status(
        model_kind,
        status="deploying",
        name=target.name,
        version=target.version,
        alias="production",
        artifact_path=target.artifact_path,
        deploy_started_at=now_iso(),
        deploy_timeout_seconds=load_timeout,
        last_error=None,
        path=args.status_path,
        lock=args.status_lock_path,
    )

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
        client.set_registered_model_alias(args.name, "production", target.version)
        set_rollback_tags(
            client,
            name=args.name,
            target_version=target.version,
            current_version=current.version if current else None,
            operator=args.operator,
            reason=args.reason,
        )
        update_model_status(
            model_kind,
            status="ready",
            name=target.name,
            version=target.version,
            alias="production",
            artifact_path=target.artifact_path,
            deploy_started_at=None,
            deploy_timeout_seconds=load_timeout,
            last_error=None,
            path=args.status_path,
            lock=args.status_lock_path,
        )
        print(json.dumps({"status": "ready", "plan": plan}, ensure_ascii=False, indent=2))
    except Exception as exc:
        error = str(exc)
        update_model_status(
            model_kind,
            status="unavailable",
            name=target.name,
            version=target.version,
            alias="production",
            artifact_path=target.artifact_path,
            deploy_started_at=None,
            deploy_timeout_seconds=load_timeout,
            last_error=error,
            path=args.status_path,
            lock=args.status_lock_path,
        )
        print(json.dumps({"status": "unavailable", "error": error, "plan": plan}, ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
