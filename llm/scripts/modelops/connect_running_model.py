#!/usr/bin/env python3
"""Inspect/adopt an existing Linux vLLM process without starting or stopping it."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from urllib.request import urlopen

from _mlflow_rest import RegistryClient, resolve_model
from _model_status import (
    DEFAULT_STATUS_PATH,
    atomic_write_json,
    deployment_lock,
    update_model_status,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def option(argv, name):
    for index, value in enumerate(argv):
        if value == name and index + 1 < len(argv):
            return argv[index + 1]
        if value.startswith(name + "="):
            return value.split("=", 1)[1]
    raise ValueError(f"Running vLLM process must explicitly specify {name}")


def fingerprint(pid):
    proc = Path(f"/proc/{pid}")
    if proc.stat().st_uid != os.geteuid():
        raise ValueError("Run this command as the existing LLM serving account")
    return (
        proc.joinpath("stat").read_text().rsplit(")", 1)[1].split()[19],
        proc.joinpath("cmdline").read_bytes(),
    )


def is_descendant(pid, parent):
    for _ in range(64):
        if pid == parent:
            return True
        if pid <= 1:
            break
        fields = Path(f"/proc/{pid}/status").read_text().splitlines()
        pid = int(next(line.split()[1] for line in fields if line.startswith("PPid:")))
    return False


def inspect_running(args):
    pid = int(Path(args.pid_file).read_text().strip())
    if pid <= 1:
        raise ValueError("Invalid engine PID")
    identity = fingerprint(pid)
    argv = identity[1].decode().strip("\0").split("\0")
    if "serve" not in argv or not any(
        "vllm" in Path(arg).name.lower() for arg in argv[:3]
    ):
        raise ValueError("PID does not identify the expected vLLM serve process")
    artifact = Path(argv[argv.index("serve") + 1])
    if not artifact.is_absolute():
        artifact = Path(f"/proc/{pid}/cwd").resolve() / artifact
    artifact = artifact.resolve()
    if not artifact.is_dir() or not artifact.is_relative_to(
        Path(args.model_root).resolve()
    ):
        raise ValueError(
            "Running model must exist inside the configured GPU model root"
        )
    if option(argv, "--port") != str(args.port):
        raise ValueError("Configured port differs from the running engine")
    if option(argv, "--served-model-name") != args.served_model_name:
        raise ValueError("Configured served model name differs from the running engine")
    listeners = subprocess.check_output(
        ["lsof", "-t", "-nP", f"-iTCP:{args.port}", "-sTCP:LISTEN"],
        text=True,
    ).split()
    if not listeners or not all(
        is_descendant(int(listener), pid) for listener in listeners
    ):
        raise ValueError(
            "Serving port is not owned by this vLLM process or its children"
        )
    for endpoint in ("/health", "/v1/models"):
        with urlopen(f"http://127.0.0.1:{args.port}{endpoint}", timeout=5) as result:
            if result.status != 200:
                raise ValueError("Running model is not healthy")
            if endpoint.endswith("models") and not any(
                item.get("id") == args.served_model_name
                for item in json.load(result).get("data", [])
            ):
                raise ValueError(
                    "Serving API does not expose the configured model name"
                )
    if fingerprint(pid) != identity:
        raise ValueError(
            "LLM process changed during inspection; retry after it is stable"
        )
    return {
        "pid": pid,
        "identity": identity,
        "artifact_path": str(artifact),
        "context_window": option(argv, "--max-model-len"),
    }


def connect(args, client=None):
    # Import only the stdlib REST deployment path. This command never calls restart.
    os.environ["MODELOPS_MLFLOW_CLIENT"] = "rest"
    from deploy_model import smoke_check, validate_deploy_target

    client = client or RegistryClient()
    with deployment_lock(args.status_path):
        running = inspect_running(args)
        model = resolve_model(client, args.name, version=args.version)
        validate_deploy_target(
            model,
            check_artifact=True,
            allowed_model_root=args.model_root,
            trusted_engine_script=args.engine_script,
            expected_port=str(args.port),
        )
        if model.model_kind != "llm" or Path(model.artifact_path).resolve() != Path(
            running["artifact_path"]
        ):
            raise ValueError(
                "Registry version does not match the model currently running on this GPU"
            )
        if model.served_model_name != args.served_model_name:
            raise ValueError(
                "Registry served model name differs from the running engine"
            )
        aliases = getattr(client.get_registered_model(args.name), "aliases", {}) or {}
        if not isinstance(aliases, dict):
            aliases = {item["alias"]: item["version"] for item in aliases}
        if aliases.get("production") is not None and str(aliases["production"]) != str(
            args.version
        ):
            raise ValueError(
                "An existing production alias differs; use explicit deployment to change it"
            )
        smoke_check(
            endpoint=f"http://127.0.0.1:{args.port}/v1",
            model_kind="llm",
            served_model_name=args.served_model_name,
            timeout_seconds=args.smoke_timeout,
        )
        if fingerprint(running["pid"]) != running["identity"]:
            raise ValueError("LLM process changed during verification")
        if "production" not in aliases:
            client.set_registered_model_alias(
                args.name, "production", str(args.version)
            )
        update_model_status(
            "llm",
            status="ready",
            name=args.name,
            version=str(args.version),
            alias="production",
            artifact_path=running["artifact_path"],
            deploy_started_at=None,
            last_error=None,
            extra={"deployment_request_id": None, "registry_sync_status": "synced"},
            path=args.status_path,
            lock=str(Path(args.status_path).with_suffix(".lock")),
        )
    return {
        "status": "connected",
        "name": args.name,
        "version": str(args.version),
        "pid": running["pid"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["inspect", "connect"])
    parser.add_argument(
        "--model-root",
        default=os.environ.get("MODEL_ROOT"),
        required=not bool(os.environ.get("MODEL_ROOT")),
    )
    parser.add_argument(
        "--engine-script",
        default=os.environ.get(
            "MLFLOW_DEPLOYMENT_ENGINE_SCRIPT", str(REPO_ROOT / "engines/llm-engine.sh")
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MLFLOW_DEPLOYMENT_PORT", "8110")),
    )
    parser.add_argument("--name", default="llm-model")
    parser.add_argument(
        "--served-model-name", default=os.environ.get("SERVED_MODEL_NAME", "llm-model")
    )
    parser.add_argument("--pid-file", default="/tmp/vllm-llm.pid")
    parser.add_argument("--version")
    parser.add_argument(
        "--output", help="Write the inspected current-model manifest here"
    )
    parser.add_argument("--status-path", default=str(DEFAULT_STATUS_PATH))
    parser.add_argument("--smoke-timeout", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.smoke_timeout <= 0:
        parser.error("Port and smoke timeout must be valid positive values")
    if not Path(args.engine_script).is_file() or not os.access(
        args.engine_script, os.X_OK
    ):
        parser.error("Trusted engine script must exist and be executable")
    if not shutil.which(os.environ.get("VLLM_BIN", "vllm")):
        parser.error("Set VLLM_BIN or activate the existing serving environment")
    if args.command == "connect":
        if not args.version:
            parser.error("connect requires --version")
        result = connect(args)
    else:
        from register_engine_models import infer_quantization

        running = inspect_running(args)
        result = {
            "versions": [
                {
                    "registered_model_name": args.name,
                    "model_kind": "llm",
                    "artifact_path": running["artifact_path"],
                    "model_name": Path(running["artifact_path"]).name,
                    "quantization": infer_quantization(running["artifact_path"]),
                    "context_window": running["context_window"],
                    "engine_script": str(Path(args.engine_script).resolve()),
                    "port": str(args.port),
                    "served_model_name": args.served_model_name,
                }
            ],
            "inspection": {
                "host": platform.node(),
                "architecture": platform.machine(),
                "python": sys.version.split()[0],
                "pid": running["pid"],
            },
        }
        if args.output:
            atomic_write_json(Path(args.output), result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
