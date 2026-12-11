#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from _mlflow_utils import configure_mlflow, resolve_model


REPO_ROOT = Path(__file__).resolve().parents[2]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Resolve an MLflow model alias or version into deployable metadata."
    )
    parser.add_argument("--name", required=True, help="Registered Model name.")
    parser.add_argument("--alias", help="Alias to resolve, for example production.")
    parser.add_argument("--version", help="Model version to resolve.")
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print JSON output.",
    )
    return parser.parse_args()


def resolved_to_dict(model: Any) -> dict[str, Any]:
    return {
        "name": model.name,
        "version": model.version,
        "alias": model.alias,
        "source": model.source,
        "model_kind": model.model_kind,
        "served_model_name": model.served_model_name,
        "artifact_path": model.artifact_path,
        "engine_script": model.engine_script,
        "port": model.port,
        "tags": model.tags,
        "registered_model_tags": model.registered_model_tags,
    }


def main() -> None:
    args = parse_args()
    if bool(args.alias) == bool(args.version):
        raise SystemExit("Exactly one of --alias or --version is required.")

    client = configure_mlflow()
    model = resolve_model(client, args.name, alias=args.alias, version=args.version)
    indent = 2 if args.pretty else None
    print(json.dumps(resolved_to_dict(model), ensure_ascii=False, indent=indent))


if __name__ == "__main__":
    main()
