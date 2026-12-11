#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
NETWORK_NAME="${NETWORK_NAME:-sc-net}"
COMMON_NETWORK_NAME="${COMMON_NETWORK_NAME:-sc-common-net}"
CHUNGBUK_NETWORK_NAME="${CHUNGBUK_NETWORK_NAME:-sc-chungbuk-net}"
JECHEON_NETWORK_NAME="${JECHEON_NETWORK_NAME:-sc-jecheon-net}"

usage_stack() {
  local stack_name="$1"
  cat <<USAGE
Usage: $(basename "$0") <command> [--stage local|staging|production] [--env-file PATH] [services...]

Stack: $stack_name

Commands:
  up              Start stack in detached mode
  down            Stop and remove stack containers
  restart         Restart stack or selected services
  ps              Show stack containers
  logs            Tail stack logs
  build           Build stack images
  pull            Pull stack images
  config          Render compose config
  stop            Stop stack or selected services
  start           Start stack or selected services
  validate-env    Validate stack env file

Examples:
  $(basename "$0") up
  $(basename "$0") up --stage production
  $(basename "$0") up --stage local --env-file .env.example
  $(basename "$0") logs
  $(basename "$0") restart <service>
USAGE
}

ensure_network() {
  mkdir -p \
    "$PROJECT_ROOT/infra/data/postgres/data" \
    "$PROJECT_ROOT/infra/data/postgres/init" \
    "$PROJECT_ROOT/infra/data/redis/data" \
    "$PROJECT_ROOT/infra/data/qdrant/storage" \
    "$PROJECT_ROOT/infra/data/rustfs" \
    "$PROJECT_ROOT/infra/data/langfuse/postgres" \
    "$PROJECT_ROOT/infra/data/langfuse/clickhouse/data" \
    "$PROJECT_ROOT/infra/data/langfuse/clickhouse/logs" \
    "$PROJECT_ROOT/infra/data/langfuse/redis" \
    "$PROJECT_ROOT/infra/data/langfuse/minio" \
    "$PROJECT_ROOT/infra/data/observability/grafana" \
    "$PROJECT_ROOT/infra/data/observability/loki" \
    "$PROJECT_ROOT/infra/data/observability/prometheus" \
    "$PROJECT_ROOT/infra/data/postgres/bootstrap"

  docker network create "$NETWORK_NAME" >/dev/null 2>&1 || true
  docker network create "$COMMON_NETWORK_NAME" >/dev/null 2>&1 || true
  docker network create "$CHUNGBUK_NETWORK_NAME" >/dev/null 2>&1 || true
  docker network create "$JECHEON_NETWORK_NAME" >/dev/null 2>&1 || true
}

stack_env_slug() {
  case "$1" in
    langfuse)
      printf '%s\n' "langfuse"
      ;;
    mlflow)
      printf '%s\n' "mlflow"
      ;;
    o11y)
      printf '%s\n' "observability"
      ;;
    *)
      printf '%s\n' ""
      ;;
  esac
}

stack_env_dir() {
  case "$1" in
    langfuse)
      printf '%s\n' "langfuse"
      ;;
    mlflow)
      printf '%s\n' "mlflow"
      ;;
    o11y)
      printf '%s\n' "o11y"
      ;;
    *)
      printf '%s\n' ""
      ;;
  esac
}

resolve_stack_env_file() {
  local stack_name="$1"
  local stage="$2"
  local explicit_env_file="$3"
  local slug env_dir

  if [[ -n "$explicit_env_file" ]]; then
    printf '%s\n' "$explicit_env_file"
    return
  fi

  slug="$(stack_env_slug "$stack_name")"
  env_dir="$(stack_env_dir "$stack_name")"
  if [[ -z "$slug" || -z "$env_dir" ]]; then
    printf '%s\n' ""
    return
  fi

  case "$stage" in
    local)
      if [[ -f "$PROJECT_ROOT/.env.$slug.local" ]]; then
        printf '%s\n' "$PROJECT_ROOT/.env.$slug.local"
      else
        printf '%s\n' "$PROJECT_ROOT/.env.$slug.example"
      fi
      ;;
    staging)
      if [[ -f "/etc/smartcity/$env_dir/.env.staging" ]]; then
        printf '%s\n' "/etc/smartcity/$env_dir/.env.staging"
      else
        printf '%s\n' "$PROJECT_ROOT/.env.$slug.staging"
      fi
      ;;
    production)
      printf '%s\n' "/etc/smartcity/$env_dir/.env.production"
      ;;
    *)
      echo "Invalid stage: $stage" >&2
      return 2
      ;;
  esac
}

validate_stack_env() {
  local stack_name="$1"
  local stage="$2"
  local env_file="$3"

  if [[ -z "$env_file" ]]; then
    return 0
  fi
  if [[ ! -f "$env_file" ]]; then
    if [[ "$stage" == "production" ]]; then
      echo "Env file not found: $env_file" >&2
      return 1
    fi
    return 0
  fi

  if [[ "$stage" != "production" ]]; then
    return 0
  fi

  if grep -q "changeme" "$env_file"; then
    echo "Production env contains forbidden placeholder: changeme" >&2
    return 1
  fi

  case "$stack_name" in
    langfuse)
      if grep -Eq "pk-lf-.*-local|sk-lf-.*-local" "$env_file"; then
        echo "Production Langfuse env contains local Langfuse placeholder keys" >&2
        return 1
      fi
      if grep -q "0000000000000000000000000000000000000000000000000000000000000000" "$env_file"; then
        echo "Production Langfuse env contains placeholder LANGFUSE_ENCRYPTION_KEY" >&2
        return 1
      fi
      ;;
    o11y)
      if grep -Eq "^GRAFANA_ADMIN_PASSWORD=admin$" "$env_file"; then
        echo "Production o11y env must not use default GRAFANA_ADMIN_PASSWORD=admin" >&2
        return 1
      fi
      ;;
  esac
}

compose_stack() {
  local compose_file="$1"
  local env_file="$2"
  shift
  shift

  local args=()
  if [[ -n "$env_file" && -f "$env_file" ]]; then
    args+=(--env-file "$env_file")
  fi
  args+=(-f "$compose_file")
  (cd "$PROJECT_ROOT" && docker compose "${args[@]}" "$@")
}

compose_current_stack() {
  local compose_file="$1"
  local env_file="$2"
  shift 2

  if [[ ${#services[@]} -gt 0 ]]; then
    compose_stack "$compose_file" "$env_file" "$@" "${services[@]}"
  else
    compose_stack "$compose_file" "$env_file" "$@"
  fi
}

run_stack() {
  local stack_name="$1"
  local compose_file="$2"
  shift 2
  local command="${1:-}"
  local stage="local"
  local env_file=""
  local resolved_env_file=""
  local services=()

  if [[ $# -gt 0 ]]; then
    shift
  fi

  if [[ -z "$command" || "$command" == "-h" || "$command" == "--help" ]]; then
    usage_stack "$stack_name"
    return 0
  fi

  while [[ $# -gt 0 ]]; do
    case "$1" in
      --stage)
        stage="${2:-}"
        shift 2
        ;;
      --env-file)
        env_file="${2:-}"
        shift 2
        ;;
      -h|--help)
        usage_stack "$stack_name"
        return 0
        ;;
      *)
        services+=("$1")
        shift
        ;;
    esac
  done

  resolved_env_file="$(resolve_stack_env_file "$stack_name" "$stage" "$env_file")"

  case "$command" in
    validate-env)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      ;;
    up)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      ensure_network
      compose_current_stack "$compose_file" "$resolved_env_file" up -d
      ;;
    down)
      compose_current_stack "$compose_file" "$resolved_env_file" down
      ;;
    restart)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      compose_current_stack "$compose_file" "$resolved_env_file" restart
      ;;
    ps)
      compose_current_stack "$compose_file" "$resolved_env_file" ps
      ;;
    logs)
      compose_current_stack "$compose_file" "$resolved_env_file" logs -f --tail="${TAIL:-100}"
      ;;
    build)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      ensure_network
      compose_current_stack "$compose_file" "$resolved_env_file" build
      ;;
    pull)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      compose_current_stack "$compose_file" "$resolved_env_file" pull
      ;;
    config)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      compose_current_stack "$compose_file" "$resolved_env_file" config
      ;;
    stop)
      compose_current_stack "$compose_file" "$resolved_env_file" stop
      ;;
    start)
      validate_stack_env "$stack_name" "$stage" "$resolved_env_file"
      compose_current_stack "$compose_file" "$resolved_env_file" start
      ;;
    *)
      echo "Unknown command: $command" >&2
      usage_stack "$stack_name" >&2
      return 2
      ;;
  esac
}
