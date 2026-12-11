#!/usr/bin/env python3
"""Process explicit MLflow UI deployment requests on the vLLM host (stdlib only)."""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from uuid import UUID

from _mlflow_rest import RegistryClient, RegistryError
from _model_status import DEFAULT_RUNTIME_DIR, DEFAULT_STATUS_PATH, now_iso, read_status, update_model_status


REPO_ROOT = Path(__file__).resolve().parents[2]
REQUEST_PREFIX = "smartcity.deploy.request."
STATUS_TAG = "smartcity.deploy.status"
AGENT_TAG = "smartcity.deploy.agent"
# 서버 여러 대 배포에서 첫 서버가 배포 전에 운영 중이던 버전을 적어 두는 태그. 실패 시 되돌릴 대상이다.
ROLLBACK_TAG = "smartcity.deploy.rollback"
PRODUCTION_ALIAS = "production"
LOG = logging.getLogger("model-deployment-agent")
TERMINAL = ("succeeded", "failed", "rolled_back")
# 에이전트 내부 상태 중 화면에는 "롤백 중"으로 보여 줄 것들.
PUBLIC_STATUS = {"restoring": "rolling_back", "awaiting_rollback": "rolling_back"}


def host_tag(base, host_id):
    """서버별 태그 이름. 서버 ID가 없으면(단일 서버) 기존 이름 그대로."""
    return f"{base}.{host_id}" if host_id else base


class DeploymentAgent:
    def __init__(self, args, client=None):
        self.args = args
        self.client = client or RegistryClient(timeout=10)
        self.stopping = False
        self.worker_lock_fd = None
        self.last_heartbeat = float("-inf")
        # GPU 서버가 여러 대이면 DEPLOY_HOST_ID/DEPLOY_HOST_ORDER를 지정한다. 지정하지 않으면
        # (단일 서버) 태그 이름과 동작이 이전과 완전히 같다.
        self.host_id = getattr(args, "host_id", "") or ""
        self.host_order = list(getattr(args, "host_order", None) or [])
        self.agent_tag = host_tag(AGENT_TAG, self.host_id)
        self.status_tag = host_tag(STATUS_TAG, self.host_id)
        if self.host_id:
            position = self.host_order.index(self.host_id)
            self.predecessors = self.host_order[:position]
            self.is_last_host = position == len(self.host_order) - 1
        else:
            self.predecessors = []
            self.is_last_host = True
        self.db_path = Path(args.database).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.db_path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS jobs (
            name TEXT NOT NULL, version TEXT NOT NULL, request_id TEXT NOT NULL,
            requested_at TEXT NOT NULL, discovered_at REAL NOT NULL,
            status TEXT NOT NULL, started_at TEXT, completed_at TEXT,
            error TEXT NOT NULL DEFAULT '', published INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(name, version, request_id)
        )""")
        # 롤백 지원 컬럼. 이전 버전으로 만들어진 DB에도 붙인다.
        existing = {row[1] for row in self.db.execute("PRAGMA table_info(jobs)")}
        for column, ddl in (
            ("rollback", "TEXT NOT NULL DEFAULT ''"),
            ("watch", "INTEGER NOT NULL DEFAULT 0"),
            ("phase_at", "REAL NOT NULL DEFAULT 0"),
        ):
            if column not in existing:
                self.db.execute(f"ALTER TABLE jobs ADD COLUMN {column} {ddl}")
        self.db.commit()

    @staticmethod
    def identity(job):
        return job["name"], job["version"], job["request_id"]

    def heartbeat(self, *, force=False):
        if not force and time.monotonic() - self.last_heartbeat < 10:
            return
        try:
            serving = read_status(Path(self.args.status_path)).get("models", {}).get("llm", {})
            serving = {
                key: value[:1800] if isinstance(value, str) else value
                for key, value in serving.items()
                if key in {
                    "status", "name", "version", "alias", "artifact_path", "updated_at",
                    "deploy_started_at", "deploy_timeout_seconds", "last_error",
                }
            }
        except (OSError, ValueError, AttributeError):
            serving = {"status": "unknown"}
        value = json.dumps(
            {
                "seen_at": now_iso(),
                "accepting": not self.stopping,
                "host": socket.gethostname(),
                "serving_status": serving.get("status", "unknown"),
                "llm": serving,
            }
        )
        for name in self.args.name:
            self.client.set_registered_model_tag(name, self.agent_tag, value)
        self.last_heartbeat = time.monotonic()

    def discover(self):
        for name in self.args.name:
            for version in self.client.iter_model_versions(name):
                if (
                    str(getattr(version, "current_stage", "")).lower()
                    == "deleted_internal"
                ):
                    continue
                for key, value in version.tags.items():
                    if not key.startswith(REQUEST_PREFIX):
                        continue
                    request_id = key[len(REQUEST_PREFIX) :]
                    try:
                        if str(UUID(request_id)) != request_id:
                            raise ValueError("non-canonical request ID")
                        payload = json.loads(value)
                        if (
                            payload.get("id") != request_id
                            or not str(version.version).isdigit()
                        ):
                            raise ValueError("invalid deployment request")
                    except (ValueError, AttributeError, TypeError):
                        LOG.warning(
                            "Ignoring invalid request for %s v%s", name, version.version
                        )
                        continue
                    with self.db:
                        self.db.execute(
                            "INSERT OR IGNORE INTO jobs(name,version,request_id,requested_at,discovered_at,status) VALUES(?,?,?,?,?,'queued')",
                            (
                                name,
                                str(version.version),
                                request_id,
                                str(payload.get("requested_at", ""))[:64],
                                time.time(),
                            ),
                        )
                        # A retried browser write or failed tag cleanup is an
                        # acknowledgement retry, never another engine restart.
                        # 여러 서버일 때 요청 태그는 마지막 서버만 지우므로, 정리 재시도도 마지막 서버만 한다.
                        if self.is_last_host:
                            self.db.execute(
                                "UPDATE jobs SET published=0 WHERE name=? AND version=? AND request_id=? AND status IN ('succeeded','failed')",
                                (name, str(version.version), request_id),
                            )

    def recover(self):
        # The worker lock is inherited by its CLI child. Recovery starts only
        # after an orphaned CLI has finished; never restart an interrupted job.
        current = (
            read_status(Path(self.args.status_path)).get("models", {}).get("llm", {})
        )
        for job in self.db.execute(
            "SELECT * FROM jobs WHERE status='deploying'"
        ).fetchall():
            succeeded = (
                current.get("deployment_request_id") == job["request_id"]
                and current.get("name") == job["name"]
                and str(current.get("version")) == job["version"]
                and current.get("status") == "ready"
                and current.get("registry_sync_status") != "pending"
            )
            self.finish(
                job,
                "succeeded" if succeeded else "failed",
                ""
                if succeeded
                else "Deployment agent restarted during the request; check the engine before retrying",
            )
        # 롤백/복구 도중 에이전트가 재시작되면 엔진 상태를 알 수 없으므로 다시 시도하지 않는다.
        for job in self.db.execute(
            "SELECT * FROM jobs WHERE status IN ('restoring','rolling_back','awaiting_rollback')"
        ).fetchall():
            self.finish(
                job,
                "failed",
                "롤백 도중 배포 에이전트가 재시작되었습니다. 이 서버의 모델 버전을 확인하세요.",
                rollback="failed",
            )

    def finish(self, job, state, error="", rollback=None):
        with self.db:
            self.db.execute(
                "UPDATE jobs SET status=?,completed_at=?,error=?,published=0,watch=0 WHERE name=? AND version=? AND request_id=?",
                (state, now_iso(), str(error)[-1800:], *self.identity(job)),
            )
            if rollback is not None:
                self.db.execute(
                    "UPDATE jobs SET rollback=? WHERE name=? AND version=? AND request_id=?",
                    (rollback, *self.identity(job)),
                )

    def publish(self, job):
        payload = {
            key: job[key]
            for key in (
                "request_id",
                "status",
                "requested_at",
                "started_at",
                "completed_at",
                "error",
            )
        }
        payload["status"] = PUBLIC_STATUS.get(payload["status"], payload["status"])
        if job["rollback"]:
            payload["rollback"] = job["rollback"]
        self.client.set_model_version_tag(
            job["name"],
            job["version"],
            self.status_tag,
            json.dumps(payload, ensure_ascii=False),
        )

    def flush_results(self):
        for job in self.db.execute(
            "SELECT * FROM jobs WHERE status IN ('succeeded','failed','rolled_back') AND published=0 ORDER BY discovered_at"
        ).fetchall():
            try:
                self.publish(job)
                if self.host_id and not self.is_last_host:
                    # 요청 태그는 모든 서버의 결과가 모인 뒤 마지막 서버가 지운다. 먼저 지우면
                    # 뒤 서버가 "요청이 삭제됨"으로 건너뛰어 서버마다 모델이 달라진다.
                    pass
                elif self.previous_hosts_finished(job):
                    self.client.delete_model_version_tag(
                        job["name"], job["version"], REQUEST_PREFIX + job["request_id"]
                    )
                else:
                    continue
            except RegistryError as error:
                if error.error_code != "RESOURCE_DOES_NOT_EXIST":
                    LOG.warning("Cannot publish completed deployment: %s", error)
                    continue
            except Exception:
                LOG.exception("Cannot publish completed deployment")
                continue
            with self.db:
                self.db.execute(
                    "UPDATE jobs SET published=1 WHERE name=? AND version=? AND request_id=?",
                    self.identity(job),
                )

    def _host_results(self, job, hosts=None):
        """이 요청에 대한 다른 서버들의 결과 태그(서버 ID -> payload). 기본은 앞 서버들."""
        version = self.client.get_model_version(job["name"], job["version"])
        results = {}
        for host in self.predecessors if hosts is None else hosts:
            try:
                payload = json.loads(version.tags.get(host_tag(STATUS_TAG, host), "{}"))
            except (ValueError, TypeError):
                payload = {}
            if isinstance(payload, dict) and payload.get("request_id") == job["request_id"]:
                results[host] = payload
        return results

    def previous_hosts_finished(self, job):
        if not self.predecessors:
            return True
        results = self._host_results(job)
        return all(results.get(host, {}).get("status") in TERMINAL for host in self.predecessors)

    def sequence_gate(self, job):
        """앞 서버의 배포 결과를 보고 이 서버가 시작해도 되는지 판단한다.

        None이면 시작, ("wait", None)이면 대기, ("fail", 사유)이면 건너뛰고 실패 처리한다.
        """
        if not self.predecessors:
            return None
        try:
            results = self._host_results(job)
        except Exception:
            LOG.exception("Cannot read previous host results; waiting")
            return ("wait", None)
        for host in self.predecessors:
            status = results.get(host, {}).get("status")
            if status in ("failed", "rolled_back"):
                error = str(results[host].get("error") or "")[:300]
                return ("fail", f"이전 서버({host}) 배포가 실패해 이 서버의 배포를 진행하지 않았습니다. {error}".strip())
            if status != "succeeded":
                # 앞 서버가 실패하면 스스로 복구하는 시간까지 기다릴 수 있다.
                limit = self.unit_seconds() * 2 * len(self.predecessors) + 300
                if time.time() - job["discovered_at"] > limit:
                    return ("fail", f"이전 서버({host})의 배포 결과를 기다리다 시간이 초과되었습니다.")
                return ("wait", None)
        return None

    def unit_seconds(self):
        """서버 한 대의 배포(또는 복구)에 걸릴 수 있는 최대 시간."""
        return self.args.load_timeout + self.args.smoke_timeout + 180

    def command(self, job, version=None):
        command = [
            sys.executable,
            str(REPO_ROOT / "scripts/modelops/deploy_model.py"),
            "--name",
            job["name"],
            "--version",
            version or job["version"],
            "--operator",
            "mlflow-ui",
            "--allowed-model-root",
            str(Path(self.args.model_root).resolve()),
            "--trusted-engine-script",
            str(Path(self.args.engine_script).resolve()),
            "--expected-port",
            str(self.args.port),
            "--status-path",
            self.args.status_path,
            "--status-lock-path",
            str(Path(self.args.status_path).with_suffix(".lock")),
            "--load-timeout-seconds",
            str(self.args.load_timeout),
            "--smoke-timeout-seconds",
            str(self.args.smoke_timeout),
        ]
        if version:
            # 이전 버전으로 되돌릴 때는 alias를 서버마다 옮기지 않는다. 전체가 되돌려진 뒤 한 번만 옮긴다.
            command.append("--no-promote-alias")
        return command

    # ---- 롤백 (서버 여러 대일 때만) -------------------------------------------------
    # 한 서버라도 새 버전 배포에 실패하면 모든 서버를 배포 전 버전으로 맞춘다.
    # 실패한 서버가 먼저 스스로 복구해 서비스를 받쳐 주고, 그 뒤 성공했던 서버들이 뒤에서부터 되돌아간다.

    def record_rollback_target(self, job):
        """첫 서버가 배포 전에 운영 중이던 버전을 적어 둔다. 다른 서버들이 같은 값으로 되돌린다."""
        if not self.host_id or self.predecessors:
            return
        try:
            previous = str(self.client.get_model_version_by_alias(job["name"], PRODUCTION_ALIAS).version)
            if previous == job["version"] or not previous.isdigit():
                return
            self.client.set_model_version_tag(
                job["name"],
                job["version"],
                ROLLBACK_TAG,
                json.dumps({"request_id": job["request_id"], "version": previous}),
            )
        except Exception:
            LOG.warning("Cannot record the previous version; rollback will be unavailable", exc_info=True)

    def rollback_target(self, job):
        """되돌릴 이전 버전. 단일 서버이거나 기록이 없으면 None."""
        if not self.host_id:
            return None
        try:
            version = self.client.get_model_version(job["name"], job["version"])
            payload = json.loads(version.tags.get(ROLLBACK_TAG, "{}"))
        except Exception:
            LOG.warning("Cannot read the rollback target", exc_info=True)
            return None
        if (
            isinstance(payload, dict)
            and payload.get("request_id") == job["request_id"]
            and str(payload.get("version", "")).isdigit()
        ):
            return str(payload["version"])
        return None

    def set_phase(self, job, state, rollback, error=None):
        """롤백 진행 상태를 저장하고 화면에 보이도록 태그에 올린다(실패해도 롤백은 계속한다)."""
        with self.db:
            self.db.execute(
                "UPDATE jobs SET status=?,rollback=?,phase_at=?,error=COALESCE(?,error) WHERE name=? AND version=? AND request_id=?",
                (state, rollback, time.time(), None if error is None else str(error)[-1800:], *self.identity(job)),
            )
        row = self.db.execute(
            "SELECT * FROM jobs WHERE name=? AND version=? AND request_id=?", self.identity(job)
        ).fetchone()
        try:
            self.publish(row)
        except Exception:
            LOG.warning("Cannot publish rollback progress", exc_info=True)
        return row

    def restore(self, job, previous, error):
        """배포에 실패한 이 서버를 이전 버전으로 복구한다."""
        job = self.set_phase(job, "restoring", "restoring")
        try:
            self.execute(job, previous, f"{job['request_id']}-restore.log", rollback=True)
        except Exception as restore_error:
            self.finish(
                job,
                "failed",
                f"{error}\n이전 버전(v{previous}) 복구도 실패했습니다. 이 서버를 점검하세요: {str(restore_error)[-300:]}",
                rollback="failed",
            )
            return
        note = f"이전 버전(v{previous})으로 복구했습니다."
        if self.predecessors:
            # 앞 서버들이 성공해 새 버전으로 떠 있다. 그 서버들이 되돌아갈 때까지 결과를 확정하지 않는다.
            self.set_phase(job, "awaiting_rollback", "restored", f"{error}\n{note}")
        else:
            self.finish(job, "failed", f"{error}\n{note}", rollback="restored")

    def finish_awaiting(self, job):
        results = self._host_results(job)
        status = {host: results.get(host, {}).get("status") for host in self.predecessors}
        active = [host for host, value in status.items() if value in ("succeeded", "rolling_back")]
        if active and time.time() - job["phase_at"] <= self.unit_seconds() * len(self.predecessors) + 300:
            return
        previous = self.rollback_target(job)
        if active:
            note = "다른 서버의 롤백이 끝나지 않았습니다. 서버별 모델 버전을 확인하세요."
        elif all(value == "rolled_back" for value in status.values()) and previous:
            try:
                self.client.set_registered_model_alias(job["name"], PRODUCTION_ALIAS, previous)
                note = f"모든 서버를 v{previous}로 되돌리고 운영 alias도 v{previous}로 복원했습니다."
            except Exception:
                LOG.warning("Cannot restore the production alias", exc_info=True)
                note = f"모든 서버를 되돌렸지만 운영 alias는 v{previous}로 복원하지 못했습니다. 직접 확인하세요."
        else:
            note = "일부 서버의 롤백이 실패했습니다. 서버별 모델 버전을 확인하세요."
        self.finish(job, "failed", f"{job['error']}\n{note}", rollback="restored")

    def watch_successors(self, job):
        """성공한 서버가 뒤 서버들의 결과를 지켜보다가, 뒤 서버가 실패해 복구되면 같이 되돌아간다."""
        successors = self.host_order[self.host_order.index(self.host_id) + 1 :]
        results = self._host_results(job, successors)

        def state(host):
            result = results.get(host) or {}
            return result.get("status"), result.get("rollback", "")

        states = [state(host) for host in successors]
        # 뒤 서버가 복구에 실패해 고장 났다면 이 서버가 유일하게 서비스 중이므로 되돌리지 않는다.
        broken = any(s == "failed" and r in ("failed", "none") for s, r in states)
        # 뒤 서버가 이전 버전을 쓰고 있는 상태(복구했거나 손대지 않음)면 이 서버도 맞춰야 한다.
        trigger = any(
            (s == "failed" and r in ("restored", "untouched")) or (s == "rolling_back" and r == "restored")
            for s, r in states
        )
        busy = any(s == "succeeded" or (s == "rolling_back" and r in ("restoring", "running")) for s, r in states)
        timed_out = time.time() - job["phase_at"] > self.unit_seconds() * 2 * len(successors) + 300
        if broken:
            self.stop_watching(job)
        elif trigger and not busy:
            previous = self.rollback_target(job)
            if previous:
                self.roll_back(job, previous)
            else:
                self.stop_watching(job)
        elif timed_out or (not trigger and all(s in TERMINAL for s, _ in states)):
            self.stop_watching(job)

    def stop_watching(self, job):
        with self.db:
            self.db.execute(
                "UPDATE jobs SET watch=0 WHERE name=? AND version=? AND request_id=?", self.identity(job)
            )

    def roll_back(self, job, previous):
        job = self.set_phase(job, "rolling_back", "running")
        self.stop_watching(job)
        try:
            self.execute(job, previous, f"{job['request_id']}-rollback.log", rollback=True)
        except Exception as error:
            self.finish(
                job,
                "failed",
                f"다른 서버 배포가 실패해 이전 버전(v{previous})으로 롤백하려 했으나 실패했습니다. 이 서버를 점검하세요: {str(error)[-300:]}",
                rollback="failed",
            )
            return
        self.finish(
            job,
            "rolled_back",
            f"다른 서버 배포가 실패해 이전 버전(v{previous})으로 롤백했습니다.",
            rollback="done",
        )

    def progress_rollbacks(self):
        """복구 중이거나 뒤 서버를 지켜보는 작업을 한 단계 진행한다."""
        for job in self.db.execute(
            "SELECT * FROM jobs WHERE status='awaiting_rollback' OR (status='succeeded' AND watch=1) ORDER BY discovered_at"
        ).fetchall():
            try:
                if job["status"] == "awaiting_rollback":
                    self.finish_awaiting(job)
                else:
                    self.watch_successors(job)
            except Exception:
                LOG.exception("Rollback step failed; retrying")

    def rollback_pending(self):
        return (
            self.db.execute(
                "SELECT 1 FROM jobs WHERE status IN ('awaiting_rollback','restoring','rolling_back') OR (status='succeeded' AND watch=1)"
            ).fetchone()
            is not None
        )

    def execute(self, job, version, log_name, *, rollback=False):
        """deploy_model.py를 실행하고 끝날 때까지 하트비트를 유지한다. 실패하면 예외를 던진다."""
        log_dir = self.db_path.parent / "deployment-logs"
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / log_name
        env = {
            **os.environ,
            "MODELOPS_MLFLOW_CLIENT": "rest",
            "MODELOPS_DEPLOYMENT_REQUEST_ID": job["request_id"],
        }
        deadline = time.monotonic() + self.unit_seconds()
        with log_file.open("wb") as output:
            process = subprocess.Popen(
                self.command(job, version if rollback else None),
                cwd=REPO_ROOT,
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                pass_fds=(self.worker_lock_fd,) if self.worker_lock_fd is not None else (),
            )
            while process.poll() is None:
                if time.monotonic() > deadline:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                    current = read_status(Path(self.args.status_path)).get("models", {}).get("llm", {})
                    if current.get("deployment_request_id") == job["request_id"]:
                        update_model_status(
                            "llm",
                            status="unavailable",
                            last_error="Deployment process timed out",
                            deploy_started_at=None,
                            path=self.args.status_path,
                            lock=str(Path(self.args.status_path).with_suffix(".lock")),
                        )
                    raise TimeoutError("Deployment process timed out; check the engine before retrying")
                try:
                    self.heartbeat()
                    if not self.stopping:
                        self.discover()
                except Exception:
                    LOG.exception("MLflow temporarily unavailable during deployment")
                time.sleep(self.args.poll_interval)
        if process.returncode:
            # Keep process logs on the host; expose a bounded error to UI.
            error = log_file.read_text(errors="replace")[-1800:].strip()
            raise RuntimeError(error or f"Deployment exited with code {process.returncode}")

    def run_job(self, job):
        attempted = False
        try:
            # Refetch first: deleted versions must not execute, and only an explicit
            # request still present in Registry is eligible for engine changes.
            version = self.client.get_model_version(job["name"], job["version"])
            if REQUEST_PREFIX + job["request_id"] not in version.tags:
                raise ValueError("Deployment request was removed before execution")
            with self.db:
                self.db.execute(
                    "UPDATE jobs SET status='deploying',started_at=? WHERE name=? AND version=? AND request_id=?",
                    (now_iso(), *self.identity(job)),
                )
            job = self.db.execute(
                "SELECT * FROM jobs WHERE name=? AND version=? AND request_id=?",
                self.identity(job),
            ).fetchone()
            # If this write fails, no engine operation has started. The failure
            # is durable locally and can be published when MLflow recovers.
            self.publish(job)
            self.record_rollback_target(job)
            attempted = True
            self.execute(job, job["version"], f"{job['request_id']}.log")
            self.finish(job, "succeeded")
        except Exception as error:
            LOG.exception("Deployment failed for %s v%s", job["name"], job["version"])
            previous = self.rollback_target(job) if attempted else None
            if previous:
                self.restore(job, previous, str(error))
            else:
                # 엔진을 건드리지 않았으면 이 서버는 이전 버전 그대로다("untouched").
                # 건드렸는데 되돌릴 대상이 없으면 상태를 알 수 없다("none").
                state = "" if not self.host_id else ("none" if attempted else "untouched")
                self.finish(job, "failed", str(error), rollback=state)
        else:
            if self.host_id and not self.is_last_host and self.rollback_target(job):
                # 뒤 서버가 실패하면 함께 되돌아가야 하므로 결과를 지켜본다.
                with self.db:
                    self.db.execute(
                        "UPDATE jobs SET watch=1,phase_at=? WHERE name=? AND version=? AND request_id=?",
                        (time.time(), *self.identity(job)),
                    )

    def tick(self):
        self.heartbeat()
        self.flush_results()
        self.discover()
        self.progress_rollbacks()
        job = None
        if not self.rollback_pending():
            job = self.db.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY discovered_at LIMIT 1"
            ).fetchone()
        if job and not self.stopping:
            gate = self.sequence_gate(job)
            if gate is None:
                self.run_job(job)
                self.heartbeat(force=True)
            elif gate[0] == "fail":
                self.finish(job, "failed", gate[1], rollback="untouched" if self.host_id else None)
        self.flush_results()

    def run(self):
        worker_lock = self.db_path.parent / "deployment-agent.lock"
        with worker_lock.open("a+") as fp:
            try:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise SystemExit(
                    "Another deployment agent (or its deployment process) is running"
                ) from error
            self.worker_lock_fd = fp.fileno()
            self.recover()
            try:
                while not self.stopping:
                    try:
                        self.tick()
                    except Exception:
                        LOG.exception("Deployment poll failed; retrying")
                    if self.args.once:
                        break
                    time.sleep(self.args.poll_interval)
            finally:
                self.stopping = True
                try:
                    self.heartbeat(force=True)
                except Exception:
                    LOG.exception("Cannot publish agent shutdown")
                self.db.close()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", action="append", default=None)
    parser.add_argument(
        "--model-root", default=os.environ.get("MODEL_ROOT", str(REPO_ROOT / "models"))
    )
    parser.add_argument(
        "--engine-script",
        default=os.environ.get("MLFLOW_DEPLOYMENT_ENGINE_SCRIPT", str(REPO_ROOT / "engines/llm-engine.sh")),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MLFLOW_DEPLOYMENT_PORT", "8110")),
    )
    parser.add_argument(
        "--database", default=os.environ.get("MLFLOW_DEPLOYMENT_DATABASE", str(DEFAULT_RUNTIME_DIR / "deployments.sqlite3"))
    )
    parser.add_argument(
        "--status-path", default=str(DEFAULT_STATUS_PATH)
    )
    parser.add_argument(
        "--host-id",
        default=os.environ.get("DEPLOY_HOST_ID", ""),
        help="GPU 서버가 여러 대일 때 이 서버의 ID(예: gpu1). 비우면 단일 서버 동작",
    )
    parser.add_argument(
        "--host-order",
        default=os.environ.get("DEPLOY_HOST_ORDER", ""),
        help="순차 배포 순서의 서버 ID 목록(쉼표 구분, 예: gpu1,gpu2). 앞 서버가 성공해야 다음 서버가 배포",
    )
    parser.add_argument("--poll-interval", type=float, default=3)
    parser.add_argument("--load-timeout", type=int, default=900)
    parser.add_argument("--smoke-timeout", type=int, default=600)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    args.name = args.name or ["llm-model"]
    args.host_order = [item.strip() for item in args.host_order.split(",") if item.strip()]
    args.host_id = args.host_id.strip()
    if args.host_id or args.host_order:
        pattern = re.compile(r"[A-Za-z0-9_-]{1,32}")
        if not args.host_id or not args.host_order:
            parser.error("--host-id and --host-order must be set together")
        if not all(pattern.fullmatch(item) for item in [args.host_id, *args.host_order]):
            parser.error("Host IDs may contain only letters, digits, '_' and '-' (max 32)")
        if len(set(args.host_order)) != len(args.host_order) or args.host_id not in args.host_order:
            parser.error("--host-order must list each host once and include --host-id")
    if (
        args.poll_interval <= 0
        or args.load_timeout <= 0
        or args.smoke_timeout <= 0
        or not 1 <= args.port <= 65535
    ):
        parser.error("Intervals/timeouts must be positive and port must be 1..65535")
    return args


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    if not Path(args.model_root).is_dir() or not Path(args.engine_script).is_file():
        raise SystemExit(
            "Model root and trusted engine script must exist on the serving host"
        )
    if not shutil.which(os.environ.get("VLLM_BIN", "vllm")):
        raise SystemExit(
            "vLLM executable not found. Start in the serving environment or set VLLM_BIN to its absolute path"
        )
    agent = DeploymentAgent(args)

    def stop(*_):
        agent.stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    agent.run()


if __name__ == "__main__":
    main()
