#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/../compose/_lib.sh"

env_file=""
stage="local"
mlflow_args=("$@")

usage() {
  cat <<EOF
Usage: $0 [--stage local|production] [--env-file PATH]

Example:
  $0 up --stage local --env-file etc/smartcity/mlflow/.env.dev

Environment:
  MLFLOW_REGISTRATION_TRACKING_URI    MLflow URL reachable from the registration container
                                      Defaults to http://mlflow-server:5000
  MLFLOW_HTTP_REQUEST_TIMEOUT         MLflow API timeout in seconds (default: 30)
  MLFLOW_HEALTH_TIMEOUT_SECONDS       Health wait timeout (default: 120)
  MLFLOW_ENGINE_MODEL_ALIAS           Alias for the serving version (default: production)
  MLFLOW_ENGINE_MODEL_FAIL_ON_MISSING true to fail if a model path in engines/*.sh is missing
  MLFLOW_ENGINE_MODEL_FORCE_NEW_VERSION true to create versions even when artifact_path exists
  MLFLOW_ENGINE_MODEL_DISCOVER_VERSIONS true to register MODEL_ROOT/llm/* directories as versions
  MLFLOW_ENGINE_MODEL_CLEANUP_ALIASES true to remove candidate/staging/previous/failed aliases (default: true)
  MLFLOW_MODEL_VERSIONS_MANIFEST      Optional JSON manifest for extra versions and vLLM options
  MODEL_ROOT                          Root model directory (default: <repo>/models)

Registration runs in a temporary container using the mlflow-server image.
Only Docker Compose is required on the host; no host Python packages are needed.
The repository and model directory are mounted read-only at their host paths.
EOF
}

for ((i = 1; i <= $#; i++)); do
  arg="${!i}"
  case "$arg" in
    --env-file|--stage)
      next=$((i + 1))
      value="${!next:-}"
      if [[ -z "$value" || "$value" == --* ]]; then
        echo "Missing value for $arg" >&2
        exit 2
      fi
      if [[ "$arg" == "--env-file" ]]; then
        env_file="$value"
      else
        stage="$value"
      fi
      ;;
    -h|--help)
      usage
      exit 0
      ;;
  esac
done

cd "$REPO_ROOT"
env_file="$(resolve_stack_env_file mlflow "$stage" "$env_file")"

if [[ ! -f "$env_file" ]]; then
  echo "Env file not found: $env_file" >&2
  exit 1
fi

validate_stack_env mlflow "$stage" "$env_file"
if [[ -n "$env_file" ]]; then
  set -a
  set +u
  # shellcheck disable=SC1090
  source "$env_file"
  set -u
  set +a
fi

absolute_host_path() {
  case "$1" in
    /*) printf '%s\n' "$1" ;;
    '~') printf '%s\n' "$HOME" ;;
    '~/'*) printf '%s/%s\n' "$HOME" "${1#\~/}" ;;
    *) printf '%s/%s\n' "$REPO_ROOT" "$1" ;;
  esac
}

if [[ "${MLFLOW_REGISTRATION_REMOTE_MODELS:-false}" == "true" ]]; then
  case "${MODEL_ROOT:-}" in /*) ;; *) echo "Remote MODEL_ROOT must be an explicit absolute GPU path" >&2; exit 2 ;; esac
  if [[ -z "${MLFLOW_MODEL_VERSIONS_MANIFEST:-}" ]]; then
    echo "Remote registration requires MLFLOW_MODEL_VERSIONS_MANIFEST" >&2; exit 2
  fi
fi
MODEL_ROOT="$(absolute_host_path "${MODEL_ROOT:-$REPO_ROOT/models}")"
if [[ "${MLFLOW_REGISTRATION_REMOTE_MODELS:-false}" != "true" && -d "$MODEL_ROOT" ]]; then
  MODEL_ROOT="$(cd "$MODEL_ROOT" && pwd -P)"
fi
MLFLOW_REGISTRATION_TRACKING_URI="${MLFLOW_REGISTRATION_TRACKING_URI:-http://mlflow-server:5000}"
MLFLOW_HEALTH_TIMEOUT_SECONDS="${MLFLOW_HEALTH_TIMEOUT_SECONDS:-120}"
if [[ ! "$MLFLOW_HEALTH_TIMEOUT_SECONDS" =~ ^[1-9][0-9]*$ ]]; then
  echo "MLFLOW_HEALTH_TIMEOUT_SECONDS must be a positive integer" >&2
  exit 2
fi

if [[ "${MLFLOW_REGISTRATION_REMOTE_MODELS:-false}" == "true" ]]; then
  case "${MODEL_ROOT}" in /*) ;; *) echo "Remote MODEL_ROOT must be absolute" >&2; exit 2 ;; esac
fi

register_args=(
  "$REPO_ROOT/scripts/modelops/register_engine_models.py"
  --engines-dir "$REPO_ROOT/engines"
  --model-root "$MODEL_ROOT"
  --wait-for-mlflow "$MLFLOW_HEALTH_TIMEOUT_SECONDS"
)

if [[ "${MLFLOW_ENGINE_MODEL_ALIAS+x}" == x ]]; then
  register_args+=(--alias "$MLFLOW_ENGINE_MODEL_ALIAS")
fi

if [[ "${MLFLOW_REGISTRATION_REMOTE_MODELS:-false}" == "true" ]]; then
  register_args+=(--remote-models --no-alias --keep-non-production-aliases)
fi
if [[ "${MLFLOW_ENGINE_MODEL_ALLOW_MISSING:-false}" == "true" ]]; then
  register_args+=(--allow-missing-artifacts)
fi

if [[ "${MLFLOW_ENGINE_MODEL_FAIL_ON_MISSING:-false}" == "true" ]]; then
  register_args+=(--fail-on-missing)
fi

if [[ "${MLFLOW_ENGINE_MODEL_FORCE_NEW_VERSION:-false}" == "true" ]]; then
  register_args+=(--force-new-version)
fi

if [[ "${MLFLOW_ENGINE_MODEL_DISCOVER_VERSIONS:-false}" != "true" ]]; then
  register_args+=(--no-discover-model-versions)
fi

if [[ "${MLFLOW_ENGINE_MODEL_CLEANUP_ALIASES:-true}" != "true" ]]; then
  register_args+=(--keep-non-production-aliases)
fi

container_args=(
  run --rm --no-deps --pull never -T
  --workdir "$REPO_ROOT"
  --volume "$REPO_ROOT:$REPO_ROOT:ro"
  --env "MODEL_ROOT=$MODEL_ROOT"
  --env "MLFLOW_TRACKING_URI=$MLFLOW_REGISTRATION_TRACKING_URI"
  --env "MLFLOW_HTTP_REQUEST_TIMEOUT=${MLFLOW_HTTP_REQUEST_TIMEOUT:-30}"
  --env "MLFLOW_REGISTRATION_GIT_SHA=$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || true)"
)

# Preserve the host paths stored in registry metadata, including external model roots.
# Do not let Docker create an empty host directory when the model root is missing.
if [[ "${MLFLOW_REGISTRATION_REMOTE_MODELS:-false}" != "true" && -d "$MODEL_ROOT" ]]; then
  container_args+=(--volume "$MODEL_ROOT:$MODEL_ROOT:ro")
fi

if [[ -n "${MLFLOW_MODEL_VERSIONS_MANIFEST:-}" ]]; then
  manifest="$(absolute_host_path "$MLFLOW_MODEL_VERSIONS_MANIFEST")"
  if [[ ! -f "$manifest" ]]; then
    echo "Model versions manifest not found: $manifest" >&2
    exit 1
  fi
  manifest="$(cd "$(dirname "$manifest")" && pwd -P)/$(basename "$manifest")"
  container_args+=(--volume "$manifest:$manifest:ro")
  register_args+=(--versions-manifest "$manifest")
elif [[ "${MLFLOW_MODEL_VERSIONS_MANIFEST+x}" == x ]]; then
  # An explicitly empty value disables the Python script's local-manifest fallback.
  register_args+=(--versions-manifest "")
fi

# Pass serving overrides and optional MLflow credentials without inheriting the
# host's Python/Conda environment into the registration container.
for variable in MODEL_BASE MODEL_NAME SERVED_MODEL_NAME MAX_MODEL_LEN PORT \
  MODEL_QUANTIZATION VLLM_EXTRA_ARGS MLFLOW_EXPERIMENT_NAME MLFLOW_EXPERIMENT_ID \
  MLFLOW_TRACKING_USERNAME MLFLOW_TRACKING_PASSWORD MLFLOW_TRACKING_TOKEN; do
  if [[ -n "${!variable:-}" ]]; then
    container_args+=(--env "$variable=${!variable}")
  fi
done

if [[ "${MLFLOW_REGISTRATION_VALIDATE_ONLY:-false}" == "true" ]]; then exit 0; fi
echo "Registering LLM model in a temporary MLflow container"
if ! docker image inspect "${MLFLOW_IMAGE:-smartcity/mlflow:3.18.0}" >/dev/null 2>&1; then
  echo "MLflow image is missing; build or import it before registration" >&2; exit 1
fi
compose_stack docker-compose.mlflow.yml "$env_file" \
  "${container_args[@]}" mlflow-server python "${register_args[@]}"
echo "LLM model registration finished."
