from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import fcntl


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUNTIME_DIR = Path(os.environ.get("MODELOPS_RUNTIME_DIR", str(REPO_ROOT / "infra/modelops")))
DEFAULT_STATUS_PATH = Path(os.environ.get("MODEL_STATUS_PATH", str(DEFAULT_RUNTIME_DIR / "model-status.json")))
DEFAULT_LOCK_PATH = DEFAULT_STATUS_PATH.with_suffix(".lock")
UNSET = object()


@contextmanager
def deployment_lock(path: str | Path | None = None):
    """Serialize engine changes across the worker, manual deploys and rollbacks."""
    target = status_path(str(path) if path else None).parent / "model-deployment.lock"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a+") as fp:
        try:
            fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Another model deployment or rollback is already running") from error
        try:
            yield
        finally:
            fcntl.flock(fp.fileno(), fcntl.LOCK_UN)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def status_path(path: str | None = None) -> Path:
    return Path(path).expanduser().resolve() if path else DEFAULT_STATUS_PATH


def lock_path(path: str | None = None) -> Path:
    if path:
        return Path(path).expanduser().resolve()
    return DEFAULT_LOCK_PATH


def empty_status() -> dict[str, Any]:
    return {"updated_at": now_iso(), "models": {}}


def read_status(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_status()
    with path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid model status JSON root: {path}")
    data.setdefault("models", {})
    return data


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with tmp_path.open("w", encoding="utf-8") as fp:
        fp.write(payload)
        fp.flush()
        os.fsync(fp.fileno())
    os.replace(tmp_path, path)
    try:
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


@contextmanager
def locked_status(
    *,
    path: str | Path | None = None,
    lock: str | Path | None = None,
) -> Iterator[tuple[Path, dict[str, Any]]]:
    target = Path(path).expanduser().resolve() if path else DEFAULT_STATUS_PATH
    lock_file = Path(lock).expanduser().resolve() if lock else DEFAULT_LOCK_PATH
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with lock_file.open("a+", encoding="utf-8") as fp:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
        try:
            data = read_status(target)
            yield target, data
        finally:
            fcntl.flock(fp.fileno(), fcntl.LOCK_UN)


def update_model_status(
    model_kind: str,
    *,
    status: str,
    name: str | None = None,
    version: str | None = None,
    alias: str | None = None,
    artifact_path: str | None = None,
    deploy_started_at: str | None | object = UNSET,
    deploy_timeout_seconds: int | None = None,
    last_error: str | None | object = UNSET,
    extra: dict[str, Any] | None = None,
    path: str | Path | None = None,
    lock: str | Path | None = None,
) -> dict[str, Any]:
    with locked_status(path=path, lock=lock) as (target, data):
        models = data.setdefault("models", {})
        current = dict(models.get(model_kind) or {})
        current["status"] = status
        if name is not None:
            current["name"] = name
        if version is not None:
            current["version"] = str(version)
        if alias is not None:
            current["alias"] = alias
        if artifact_path is not None:
            current["artifact_path"] = artifact_path
        if deploy_started_at is not UNSET:
            current["deploy_started_at"] = deploy_started_at
        if deploy_timeout_seconds is not None:
            current["deploy_timeout_seconds"] = deploy_timeout_seconds
        if last_error is not UNSET:
            current["last_error"] = last_error
        if extra:
            current.update(extra)
        current["updated_at"] = now_iso()
        models[model_kind] = current
        data["updated_at"] = current["updated_at"]
        atomic_write_json(target, data)
        return current
