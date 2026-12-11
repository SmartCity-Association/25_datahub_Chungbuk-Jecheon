#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

COMPOSE_FILE="docker-compose.common-infra.yml"
PROJECT_NAME="${COMMON_INFRA_PROJECT_NAME:-sc-common-infra}"
COMMON_NETWORK_NAME="${COMMON_NETWORK_NAME:-sc-common-net}"
RUSTFS_CONTAINER_USER="${RUSTFS_CONTAINER_USER:-$(id -u):$(id -g)}"
STAGE="local"
ENV_FILE=""

usage() {
  cat <<USAGE
Usage: $(basename "$0") <command> [--stage local|staging|production] [--env-file PATH] [services...]

Commands:
  up       Start common infra
  down     Stop common infra
  restart  Restart common infra or selected services
  ps       Show containers
  logs     Tail logs
  build    Build images
  pull     Pull images
  config   Render compose config
  stop     Stop containers
  start    Start containers
  validate-env Validate common infra env file

Examples:
  $(basename "$0") up --stage local
  $(basename "$0") up --stage production
  $(basename "$0") logs postgres
USAGE
}

resolve_env_file() {
  if [[ -n "$ENV_FILE" ]]; then
    return
  fi

  case "$STAGE" in
    local)
      ENV_FILE="$PROJECT_ROOT/.env.common.local"
      [[ -f "$ENV_FILE" ]] || ENV_FILE="$PROJECT_ROOT/.env"
      ;;
    staging)
      if [[ -f "/etc/smartcity/common/.env.staging" ]]; then
        ENV_FILE="/etc/smartcity/common/.env.staging"
      else
        ENV_FILE="$PROJECT_ROOT/.env.common.staging"
      fi
      ;;
    production)
      ENV_FILE="/etc/smartcity/common/.env.production"
      ;;
    *)
      echo "Invalid stage: $STAGE" >&2
      exit 2
      ;;
  esac
}

ensure_common_paths() {
  mkdir -p \
    "$PROJECT_ROOT/infra/data/common/postgres/data" \
    "$PROJECT_ROOT/infra/data/common/rustfs" \
    "$PROJECT_ROOT/infra/data/common/rustfs-logs" \
    "$PROJECT_ROOT/infra/data/postgres/init" \
    "$PROJECT_ROOT/infra/data/postgres/bootstrap"

  docker network create "$COMMON_NETWORK_NAME" >/dev/null 2>&1 || true
}

load_env_value() {
  local key="$1"
  if [[ ! -f "$ENV_FILE" ]]; then
    return 0
  fi
  awk -F= -v key="$key" '
    $0 !~ /^[[:space:]]*#/ && $1 == key {
      sub(/^[^=]*=/, "", $0)
      gsub(/^["'\'']|["'\'']$/, "", $0)
      print $0
      exit
    }
  ' "$ENV_FILE"
}

validate_env() {
  if [[ ! -f "$ENV_FILE" ]]; then
    if [[ "$STAGE" == "production" ]]; then
      echo "Env file not found: $ENV_FILE" >&2
      exit 1
    fi
    return
  fi

  if [[ "$STAGE" == "production" ]]; then
    local bad_patterns=("changeme")
    local pattern
    for pattern in "${bad_patterns[@]}"; do
      if grep -q "$pattern" "$ENV_FILE"; then
        echo "Production env contains forbidden placeholder: $pattern" >&2
        exit 1
      fi
    done

    local rustfs_insecure
    rustfs_insecure="$(load_env_value RUSTFS_ALLOW_INSECURE_DEFAULT_CREDENTIALS)"
    if [[ "$rustfs_insecure" == "true" ]]; then
      echo "Production env must not enable RUSTFS_ALLOW_INSECURE_DEFAULT_CREDENTIALS" >&2
      exit 1
    fi
  fi
}

docker_compose() {
  local args=(--project-name "$PROJECT_NAME")
  if [[ -f "$ENV_FILE" ]]; then
    args+=(--env-file "$ENV_FILE")
  fi
  args+=(-f "$COMPOSE_FILE")
  (
    cd "$PROJECT_ROOT" && \
    COMMON_NETWORK_NAME="$COMMON_NETWORK_NAME" \
    RUSTFS_CONTAINER_USER="$RUSTFS_CONTAINER_USER" \
    docker compose "${args[@]}" "$@"
  )
}

docker_compose_with_services() {
  if [[ ${#services[@]} -gt 0 ]]; then
    docker_compose "$@" "${services[@]}"
  else
    docker_compose "$@"
  fi
}

command="${1:-}"
if [[ $# -gt 0 ]]; then
  shift
fi

services=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --stage)
      STAGE="${2:-}"
      shift 2
      ;;
    --env-file)
      ENV_FILE="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      services+=("$1")
      shift
      ;;
  esac
done

if [[ -z "$command" || "$command" == "-h" || "$command" == "--help" ]]; then
  usage
  exit 0
fi

resolve_env_file

case "$command" in
  validate-env)
    validate_env
    ;;
  up)
    validate_env
    ensure_common_paths
    docker_compose_with_services up -d
    ;;
  down)
    docker_compose_with_services down
    ;;
  restart|ps|build|pull|config|stop|start)
    validate_env
    if [[ "$command" == "build" ]]; then
      ensure_common_paths
    fi
    docker_compose_with_services "$command"
    ;;
  logs)
    docker_compose_with_services logs -f --tail="${TAIL:-100}"
    ;;
  *)
    echo "Unknown command: $command" >&2
    usage >&2
    exit 2
    ;;
esac
