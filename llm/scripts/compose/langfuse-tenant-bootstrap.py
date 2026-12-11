#!/usr/bin/env python3
"""Bootstrap tenant Langfuse projects and project API keys."""

from __future__ import annotations

import argparse
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TENANTS = {
    "chungbuk": {"tenant_id": "chungbuk-do", "name": "SmartCity Chungbuk", "env": ".env.chungbuk.example"},
    "jecheon": {"tenant_id": "jecheon-si", "name": "SmartCity Jecheon", "env": ".env.jecheon.example"},
}


def load_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(f"Env file not found: {path}")
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key.strip()] = value
    return values


def default_langfuse_env(stage: str) -> Path:
    if stage == "local":
        local = PROJECT_ROOT / ".env.langfuse.local"
        return local if local.exists() else PROJECT_ROOT / ".env.langfuse.example"
    if stage == "staging":
        on_prem = Path("/etc/smartcity/langfuse/.env.staging")
        return on_prem if on_prem.exists() else PROJECT_ROOT / ".env.langfuse.staging"
    if stage == "production":
        return Path("/etc/smartcity/langfuse/.env.production")
    raise SystemExit(f"Invalid stage: {stage}")


def default_tenant_env(alias: str, stage: str) -> Path:
    if stage == "local":
        local = PROJECT_ROOT / f".env.{alias}.local"
        return local if local.exists() else PROJECT_ROOT / TENANTS[alias]["env"]
    if stage == "staging":
        on_prem = Path(f"/etc/smartcity/{alias}/.env.staging")
        return on_prem if on_prem.exists() else PROJECT_ROOT / f".env.{alias}.staging"
    if stage == "production":
        return Path(f"/etc/smartcity/{alias}/.env.production")
    raise SystemExit(f"Invalid stage: {stage}")


class LangfuseClient:
    def __init__(self, base_url: str, public_key: str, secret_key: str) -> None:
        self.base_url = base_url.rstrip("/")
        token = base64.b64encode(f"{public_key}:{secret_key}".encode("utf-8")).decode("ascii")
        self.headers = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(f"{self.base_url}{path}", data=body, headers=self.headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise SystemExit(f"Langfuse API {method} {path} failed: HTTP {exc.code} {detail}") from exc
        except urllib.error.URLError as exc:
            raise SystemExit(f"Langfuse API {method} {path} failed: {exc.reason}") from exc
        return json.loads(raw) if raw else {}


def require_prefixed(value: str, prefix: str, name: str) -> None:
    if not value or not value.startswith(prefix):
        raise SystemExit(f"{name} must be set and start with {prefix!r}")


def reject_placeholder_key(value: str, name: str, *, stage: str) -> None:
    if stage == "local":
        return
    if value.endswith("-local") or "-local-" in value:
        raise SystemExit(f"{name} contains a local/example Langfuse key in {stage} stage")


def ensure_project(client: LangfuseClient, *, alias: str, tenant_id: str, name: str) -> dict[str, Any]:
    projects = client.request("GET", "/api/public/organizations/projects").get("projects", [])
    for project in projects:
        metadata = project.get("metadata") or {}
        if metadata.get("tenant_id") == tenant_id or project.get("name") == name:
            print(f"OK project exists: {alias} -> {project['id']} ({project['name']})")
            return project

    project = client.request(
        "POST",
        "/api/public/projects",
        {
            "name": name,
            "retention": 0,
            "metadata": {
                "tenant_id": tenant_id,
                "tenant_slug": alias,
                "managed_by": "scripts/compose/langfuse-tenant-bootstrap.py",
            },
        },
    )
    print(f"OK project created: {alias} -> {project['id']} ({project['name']})")
    return project


def ensure_project_key(
    client: LangfuseClient,
    *,
    project_id: str,
    alias: str,
    public_key: str,
    secret_key: str,
) -> None:
    require_prefixed(public_key, "pk-lf-", f"{alias} LANGFUSE_PUBLIC_KEY")
    require_prefixed(secret_key, "sk-lf-", f"{alias} LANGFUSE_SECRET_KEY")
    keys = client.request("GET", f"/api/public/projects/{urllib.parse.quote(project_id)}/apiKeys").get("apiKeys", [])
    if any(key.get("publicKey") == public_key for key in keys):
        print(f"OK project key exists: {alias} -> {public_key}")
        return

    client.request(
        "POST",
        f"/api/public/projects/{urllib.parse.quote(project_id)}/apiKeys",
        {"note": f"smartcity-{alias}", "publicKey": public_key, "secretKey": secret_key},
    )
    print(f"OK project key created: {alias} -> {public_key}")


def bootstrap_tenant(client: LangfuseClient, alias: str, env: dict[str, str], *, stage: str) -> None:
    tenant_id = env.get("TENANT_ID") or TENANTS[alias]["tenant_id"]
    project_name = env.get("LANGFUSE_PROJECT_NAME") or TENANTS[alias]["name"]
    public_key = env.get("LANGFUSE_PUBLIC_KEY", "")
    secret_key = env.get("LANGFUSE_SECRET_KEY", "")
    reject_placeholder_key(public_key, f"{alias} LANGFUSE_PUBLIC_KEY", stage=stage)
    reject_placeholder_key(secret_key, f"{alias} LANGFUSE_SECRET_KEY", stage=stage)
    project = ensure_project(client, alias=alias, tenant_id=tenant_id, name=project_name)
    ensure_project_key(client, project_id=project["id"], alias=alias, public_key=public_key, secret_key=secret_key)

    verifier = LangfuseClient(client.base_url, public_key, secret_key)
    linked = verifier.request("GET", "/api/public/projects").get("data", [])
    if not any(item.get("id") == project["id"] for item in linked):
        raise SystemExit(f"Created key for {alias} did not resolve back to project {project['id']}")
    print(f"OK verified project key: {alias}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tenant", choices=["chungbuk", "jecheon", "all"])
    parser.add_argument("--stage", choices=["local", "staging", "production"], default="local")
    parser.add_argument("--langfuse-env-file", type=Path)
    parser.add_argument("--tenant-env-file", type=Path, help="Only valid with a single tenant")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.tenant == "all" and args.tenant_env_file:
        raise SystemExit("--tenant-env-file cannot be used with tenant=all")

    langfuse_env = load_env_file(args.langfuse_env_file or default_langfuse_env(args.stage))
    base_url = (
        os.getenv("LANGFUSE_BOOTSTRAP_URL")
        or langfuse_env.get("LANGFUSE_BOOTSTRAP_URL")
        or langfuse_env.get("LANGFUSE_BASE_URL")
        or "http://localhost:13000"
    )
    org_public_key = os.getenv("LANGFUSE_ORG_PUBLIC_KEY") or langfuse_env.get("LANGFUSE_ORG_PUBLIC_KEY", "")
    org_secret_key = os.getenv("LANGFUSE_ORG_SECRET_KEY") or langfuse_env.get("LANGFUSE_ORG_SECRET_KEY", "")
    require_prefixed(org_public_key, "pk-lf-", "LANGFUSE_ORG_PUBLIC_KEY")
    require_prefixed(org_secret_key, "sk-lf-", "LANGFUSE_ORG_SECRET_KEY")
    reject_placeholder_key(org_public_key, "LANGFUSE_ORG_PUBLIC_KEY", stage=args.stage)
    reject_placeholder_key(org_secret_key, "LANGFUSE_ORG_SECRET_KEY", stage=args.stage)

    client = LangfuseClient(base_url, org_public_key, org_secret_key)
    aliases = ["chungbuk", "jecheon"] if args.tenant == "all" else [args.tenant]
    for alias in aliases:
        tenant_env = load_env_file(args.tenant_env_file or default_tenant_env(alias, args.stage))
        bootstrap_tenant(client, alias, tenant_env, stage=args.stage)


if __name__ == "__main__":
    main()
