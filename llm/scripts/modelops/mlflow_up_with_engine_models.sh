#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [[ $# -eq 0 ]]; then set -- up; fi
if [[ "$1" == -h || "$1" == --help ]]; then
  echo "Usage: $0 up [--stage local|production] [--env-file PATH]"
  exit 0
fi
if [[ "$1" != up ]]; then
  echo "This wrapper only supports the mlflow 'up' command." >&2
  exit 2
fi
MLFLOW_REGISTRATION_VALIDATE_ONLY=true "$REPO_ROOT/scripts/modelops/mlflow_register_engine_models.sh" "$@"
"$REPO_ROOT/scripts/compose/mlflow.sh" "$@"
"$REPO_ROOT/scripts/modelops/mlflow_register_engine_models.sh" "$@"
