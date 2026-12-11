#!/usr/bin/env python3
"""Build a complete WAS image bundle online, then verify/load it offline (stdlib only)."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
STACKS = ("common-infra", "app-infra", "app", "mlflow", "model-lb", "langfuse", "observability")
TENANTS = {"chungbuk": "충청북도", "jecheon": "제천시"}
PLATFORMS = ("linux/amd64", "linux/arm64")


def docker(*args, capture=False, env=None):
    result = subprocess.run(
        ["docker", *map(str, args)], cwd=ROOT, env=env, check=True,
        text=True, stdout=subprocess.PIPE if capture else None,
    )
    return result.stdout.strip() if capture else None


def build_environment():
    # Ignore the build host's application secrets, local .env and deployment overrides.
    keys = {"COMPOSE_FILE", "COMPOSE_PROFILES", "COMPOSE_PROJECT_NAME", "DOCKER_DEFAULT_PLATFORM"}
    for stack in STACKS:
        keys.update(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)", (ROOT / f"docker-compose.{stack}.yml").read_text()))
    env = {key: value for key, value in os.environ.items() if key not in keys and not key.startswith("COMPOSE_")}
    env.update(MODEL_GPU1_HOST="gpu1.example.invalid", MODEL_GPU2_HOST="gpu2.example.invalid")
    return env


def configurations():
    env = build_environment()
    return {
        stack: json.loads(docker(
            "compose", "--env-file", os.devnull, "--profile", "*",
            "-f", ROOT / f"docker-compose.{stack}.yml", "config", "--format", "json",
            capture=True, env=env,
        ))
        for stack in STACKS
    }


def override_text(services, images, platform):
    lines = ["# Generated image lock for offline use. Merge after the matching base Compose file.", "services:"]
    for name, service in services.items():
        lines.extend([
            f"  {name}:", f"    image: {images[name]}",
            f"    platform: {platform}", "    pull_policy: never",
        ])
        if "build" in service:
            lines.append("    build: !reset null")
        if name in ("rag-worker", "ingest-worker"):
            lines.extend(["    environment:", '      HF_HUB_OFFLINE: "1"', '      HF_HUB_DISABLE_TELEMETRY: "1"'])
            if name == "ingest-worker":
                lines.append("      DOCLING_ARTIFACTS_PATH: /opt/smartcity/assets/docling")
    return "\n".join(lines) + "\n"


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def inspect_image(image):
    return json.loads(docker("image", "inspect", "--format", "{{json .}}", image, capture=True))


def image_platform(info):
    return f"{info['Os']}/{info['Architecture']}"


def build(bundle, platform, release):
    bundle = bundle.resolve()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}", release) or release in ("latest", "local"):
        raise ValueError("Use a concrete release tag (max 101 characters), not latest/local")
    if bundle.exists() and any(bundle.iterdir()):
        raise ValueError(f"Bundle directory must be empty: {bundle}")
    configs = configurations()  # Fail before building if any Compose file cannot be resolved.
    bundle.mkdir(parents=True, exist_ok=True)
    (bundle / "compose").mkdir()
    records = {}
    pulled = {}
    locks = {}

    def prepare(stack, name, service, tenant=None):
        source = service.get("image")
        if "build" not in service and source in pulled:
            return pulled[source]
        suffix = f"-{tenant}" if tenant else ""
        image = f"smartcity/offline/{stack}/{name}{suffix}:{release}"
        if "build" in service:
            spec = service["build"]
            args = dict(spec.get("args") or {})
            if tenant:
                args["NEXT_PUBLIC_TENANT_NAME"] = TENANTS[tenant]
            if name in ("rag-worker", "ingest-worker"):
                args["OFFLINE_ASSETS"] = "true"
            command = ["build", "--platform", platform, "--tag", image]
            command.extend(["--file", str(Path(spec["context"]) / spec.get("dockerfile", "Dockerfile"))])
            for key, value in args.items():
                if value is None:
                    raise ValueError(f"Unresolved build argument: {stack}/{name}: {key}")
                command.extend(["--build-arg", f"{key}={value}"])
            command.append(spec["context"])
            docker(*command)
        else:
            if not source:
                raise ValueError(f"Missing image: {stack}/{name}")
            docker("pull", "--platform", platform, source)
            docker("tag", source, image)
            pulled[source] = image
        info = inspect_image(image)
        if image_platform(info) != platform:
            raise ValueError(f"Image has wrong platform: {image}")
        records[image] = {"id": info["Id"], "platform": platform, "source": source if "build" not in service else "build"}
        return image

    for stack, config in configs.items():
        services = config["services"]
        images = {name: prepare(stack, name, service) for name, service in services.items()
                  if not (stack == "app" and name in ("chatbot", "admin-fe"))}
        variants = TENANTS if stack == "app" else (None,)
        for tenant in variants:
            selected = dict(images)
            if tenant:
                for name in ("chatbot", "admin-fe"):
                    selected[name] = prepare(stack, name, services[name], tenant)
            filename = f"compose/{stack}{'-' + tenant if tenant else ''}.yml"
            (bundle / filename).write_text(override_text(services, selected, platform))
            locks[filename] = selected

    env = {
        "IMAGE_PLATFORM": platform, "OFFLINE_RELEASE": release,
        "MLFLOW_IMAGE": locks["compose/mlflow.yml"]["mlflow-server"],
        "MLFLOW_POSTGRES_IMAGE": locks["compose/mlflow.yml"]["mlflow-postgres"],
        "CHAT_API_IMAGE": locks["compose/app-chungbuk.yml"]["chat-api"],
    }
    (bundle / "images.env").write_text("".join(f"{key}={value}\n" for key, value in env.items()))
    manifest = {"format": 1, "release": release, "platform": platform, "images": records, "compose": locks}
    (bundle / "images.manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    docker("save", "--output", bundle / "images.tar", *records)
    files = ["images.tar", "images.env", "images.manifest.json", *locks]
    (bundle / "SHA256SUMS").write_text("".join(f"{digest(bundle / name)}  {name}\n" for name in files))
    print(f"Bundle ready: {bundle} ({len(records)} images). No services were started.")


def verify_bundle(bundle):
    bundle = bundle.resolve()
    checked = set()
    for line in (bundle / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split("  ", 1)
        path = bundle / name
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or not path.resolve().is_relative_to(bundle):
            raise ValueError("Invalid checksum entry")
        if name in checked or digest(path) != expected:
            raise ValueError(f"Bundle checksum mismatch: {name}")
        checked.add(name)
    if not {"images.tar", "images.env", "images.manifest.json"}.issubset(checked):
        raise ValueError("Incomplete bundle checksum list")
    manifest = json.loads((bundle / "images.manifest.json").read_text())
    required_locks = {f"compose/{name}.yml" for name in (*[stack for stack in STACKS if stack != 'app'], 'app-chungbuk', 'app-jecheon')}
    if manifest.get("format") != 1 or set(manifest.get("compose", {})) != required_locks or not required_locks.issubset(checked):
        raise ValueError("Incomplete bundle Compose lock files")
    if not manifest.get("images") or manifest.get("platform") not in PLATFORMS:
        raise ValueError("Invalid image manifest")
    for images in manifest["compose"].values():
        if not set(images.values()).issubset(manifest["images"]):
            raise ValueError("Compose references an image missing from the bundle")
    return manifest


def load(bundle, check_only=False):
    bundle = bundle.resolve()
    manifest = verify_bundle(bundle)
    actual = docker("version", "--format", "{{.Server.Os}}/{{.Server.Arch}}", capture=True)
    if manifest["platform"] != actual:
        raise ValueError(f"Bundle platform {manifest['platform']} differs from Docker server {actual}")
    if not check_only:
        docker("load", "--input", bundle / "images.tar")
    for image, expected in manifest["images"].items():
        info = inspect_image(image)
        if info["Id"] != expected["id"] or image_platform(info) != actual or expected["platform"] != actual:
            raise ValueError(f"Local image does not match bundle: {image}")
    print("Images verified. Start Compose with the matching bundle/compose override. No build or pull is needed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="Connected host: build/pull/save all WAS images")
    build_parser.add_argument("bundle", type=Path)
    build_parser.add_argument("platform", choices=PLATFORMS)
    build_parser.add_argument("release")
    for command in ("load", "check"):
        subparser = commands.add_parser(command, help="Offline: verify and load/check images, without starting services")
        subparser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args.bundle.resolve(), args.platform, args.release)
        else:
            load(args.bundle.resolve(), check_only=args.command == "check")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        print(f"Offline bundle failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
