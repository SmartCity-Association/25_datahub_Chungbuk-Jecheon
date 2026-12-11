#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

APP_COMPOSE_FILE="docker-compose.app.yml"
APP_INFRA_COMPOSE_FILE="docker-compose.app-infra.yml"
COMMON_NETWORK_NAME="${COMMON_NETWORK_NAME:-sc-common-net}"

STAGE="local"
ENV_FILE=""
COMMON_ENV_FILE=""
RESET_APPLY="false"
RESET_EXPECTED_HOST=""
RESET_EXPECTED_DOCUMENTS=""
RESET_EXPECTED_CHUNKS=""
RESET_EXPECTED_QDRANT_POINTS=""
RESET_EXPECTED_RUSTFS_OBJECTS=""
RESET_CONFIRMATION=""
RESET_NO_BACKUP_ACKNOWLEDGED="false"

usage() {
  cat <<USAGE
Usage: $(basename "$0") <command> <tenant> [--stage local|staging|production] [--env-file PATH] [--common-env-file PATH] [services...]

Tenants:
  chungbuk
  jecheon

Commands:
  up            Start tenant app-infra and app
  down          Stop tenant app and app-infra
  restart       Restart tenant app or selected services
  ps            Show tenant containers
  logs          Tail tenant logs
  build         Build tenant app images
  pull          Pull tenant images
  config        Render app-infra and app compose config
  migrate       Run chat-api/admin-api Alembic migrations
  bootstrap     Bootstrap Qdrant collection via ingest-worker
  reset-documents
                Inventory document stores, or reset them with guarded --apply
  health        Check gateway, chat and admin HTTP health
  validate-env  Validate tenant env file

Examples:
  $(basename "$0") up chungbuk --stage local
  $(basename "$0") up jecheon --stage production
  $(basename "$0") logs chungbuk --stage production rag-worker
  $(basename "$0") reset-documents chungbuk --stage local --env-file .env.chungbuk.local
USAGE
}

resolve_tenant() {
  case "$TENANT_ALIAS" in
    chungbuk)
      TENANT_ID="chungbuk-do"
      TENANT_NAME="충청북도"
      APP_PROJECT_NAME="sc-chungbuk-app"
      APP_INFRA_PROJECT_NAME="sc-chungbuk-app-infra"
      TENANT_NETWORK_NAME="sc-chungbuk-net"
      TENANT_DATA_ROOT="${TENANT_DATA_ROOT:-$PROJECT_ROOT/infra/data/chungbuk}"
      LOCAL_ENV_FILE="$PROJECT_ROOT/.env.chungbuk.local"
      STAGING_ENV_FILE="/etc/smartcity/chungbuk/.env.staging"
      PRODUCTION_ENV_FILE="/etc/smartcity/chungbuk/.env.production"
      ;;
    jecheon)
      TENANT_ID="jecheon-si"
      TENANT_NAME="제천시"
      APP_PROJECT_NAME="sc-jecheon-app"
      APP_INFRA_PROJECT_NAME="sc-jecheon-app-infra"
      TENANT_NETWORK_NAME="sc-jecheon-net"
      TENANT_DATA_ROOT="${TENANT_DATA_ROOT:-$PROJECT_ROOT/infra/data/jecheon}"
      LOCAL_ENV_FILE="$PROJECT_ROOT/.env.jecheon.local"
      STAGING_ENV_FILE="/etc/smartcity/jecheon/.env.staging"
      PRODUCTION_ENV_FILE="/etc/smartcity/jecheon/.env.production"
      ;;
    *)
      echo "Invalid tenant: $TENANT_ALIAS" >&2
      usage >&2
      exit 2
      ;;
  esac
}

resolve_env_file() {
  if [[ -n "$ENV_FILE" ]]; then
    return
  fi

  case "$STAGE" in
    local)
      ENV_FILE="$LOCAL_ENV_FILE"
      ;;
    staging)
      if [[ -f "$STAGING_ENV_FILE" ]]; then
        ENV_FILE="$STAGING_ENV_FILE"
      else
        ENV_FILE="$PROJECT_ROOT/.env.$TENANT_ALIAS.staging"
      fi
      ;;
    production)
      ENV_FILE="$PRODUCTION_ENV_FILE"
      ;;
    *)
      echo "Invalid stage: $STAGE" >&2
      exit 2
      ;;
  esac
}

ensure_paths() {
  mkdir -p \
    "$TENANT_DATA_ROOT/redis" \
    "$TENANT_DATA_ROOT/qdrant"

  docker network create "$COMMON_NETWORK_NAME" >/dev/null 2>&1 || true
  docker network create "$TENANT_NETWORK_NAME" >/dev/null 2>&1 || true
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

strip_trailing_slash() {
  local value="$1"
  printf '%s\n' "${value%/}"
}

origin_from_host_port() {
  local host="$1"
  local port="$2"
  if [[ -z "$host" ]]; then
    return 0
  fi
  if [[ "$host" == http://* || "$host" == https://* ]]; then
    strip_trailing_slash "$host"
  else
    printf 'http://%s:%s\n' "$host" "$port"
  fi
}

is_localhost_url() {
  local value="$1"
  [[ "$value" == *"localhost"* || "$value" == *"127.0.0.1"* ]]
}

should_use_derived_public_url() {
  local existing="$1"
  local derived_origin="$2"
  if [[ -z "$existing" ]]; then
    return 0
  fi
  if ! is_localhost_url "$derived_origin" && is_localhost_url "$existing"; then
    return 0
  fi
  return 1
}

should_replace_local_origin() {
  local public_server_host="$1"
  local existing_origin="$2"
  [[ -n "$public_server_host" ]] || return 1
  is_localhost_url "$public_server_host" && return 1
  [[ -z "$existing_origin" ]] && return 0
  is_localhost_url "$existing_origin"
}

derive_public_auth_env() {
  local public_server_host admin_ui_port
  local admin_ui_origin object_storage_public_url object_storage_port existing

  public_server_host="$(load_env_value PUBLIC_SERVER_HOST)"
  admin_ui_port="$(load_env_value ADMIN_UI_PORT)"
  admin_ui_origin="$(load_env_value ADMIN_UI_PUBLIC_ORIGIN)"
  object_storage_public_url="$(load_env_value OBJECT_STORAGE_PUBLIC_URL)"
  object_storage_port="$(load_env_value RUSTFS_PORT)"

  admin_ui_port="${admin_ui_port:-3001}"
  object_storage_port="${object_storage_port:-9000}"
  if should_replace_local_origin "$public_server_host" "$admin_ui_origin"; then
    admin_ui_origin="$(origin_from_host_port "$public_server_host" "$admin_ui_port")"
  fi
  if should_replace_local_origin "$public_server_host" "$object_storage_public_url"; then
    export OBJECT_STORAGE_PUBLIC_URL="$(origin_from_host_port "$public_server_host" "$object_storage_port")"
  elif [[ -n "$object_storage_public_url" ]]; then
    export OBJECT_STORAGE_PUBLIC_URL="$(strip_trailing_slash "$object_storage_public_url")"
  fi
  admin_ui_origin="$(strip_trailing_slash "${admin_ui_origin:-$(origin_from_host_port "$public_server_host" "$admin_ui_port")}")"

  if [[ -n "$admin_ui_origin" ]]; then
    existing="$(load_env_value ADMIN_API_AUTH_OIDC_REDIRECT_URI)"
    if should_use_derived_public_url "$existing" "$admin_ui_origin"; then
      export ADMIN_API_AUTH_OIDC_REDIRECT_URI="$admin_ui_origin/api/admin/auth/callback"
    else
      export ADMIN_API_AUTH_OIDC_REDIRECT_URI="$existing"
    fi
    existing="$(load_env_value ADMIN_API_AUTH_FRONTEND_REDIRECT_URL)"
    if should_use_derived_public_url "$existing" "$admin_ui_origin"; then
      export ADMIN_API_AUTH_FRONTEND_REDIRECT_URL="$admin_ui_origin/dashboard"
    else
      export ADMIN_API_AUTH_FRONTEND_REDIRECT_URL="$existing"
    fi
  fi
}

resolve_common_env_file() {
  if [[ -n "$COMMON_ENV_FILE" ]]; then
    return
  fi

  if [[ -n "$ENV_FILE" ]]; then
    local env_base env_dir env_parent inferred_common_env
    env_base="$(basename "$ENV_FILE")"
    env_dir="$(dirname "$ENV_FILE")"
    env_parent="$(dirname "$env_dir")"
    inferred_common_env="$env_parent/common/$env_base"
    if [[ "$(basename "$env_dir")" == "$TENANT_ALIAS" && "$env_base" == .env.* && -f "$inferred_common_env" ]]; then
      COMMON_ENV_FILE="$inferred_common_env"
      return
    fi
  fi

  case "$STAGE" in
    local)
      if [[ -f "$PROJECT_ROOT/.env.common.local" ]]; then
        COMMON_ENV_FILE="$PROJECT_ROOT/.env.common.local"
      else
        COMMON_ENV_FILE="$PROJECT_ROOT/.env.common.example"
      fi
      ;;
    staging)
      if [[ -f "/etc/smartcity/common/.env.staging" ]]; then
        COMMON_ENV_FILE="/etc/smartcity/common/.env.staging"
      else
        COMMON_ENV_FILE="$PROJECT_ROOT/.env.common.staging"
      fi
      ;;
    production)
      COMMON_ENV_FILE="/etc/smartcity/common/.env.production"
      ;;
    *)
      echo "Invalid stage: $STAGE" >&2
      exit 2
      ;;
  esac
}

validate_env() {
  if [[ ! -f "$ENV_FILE" ]]; then
    echo "Env file not found: $ENV_FILE" >&2
    exit 1
  fi

  local env_tenant_id object_storage_prefix
  env_tenant_id="$(load_env_value TENANT_ID)"
  if [[ -n "$env_tenant_id" && "$env_tenant_id" != "$TENANT_ID" ]]; then
    echo "TENANT_ID mismatch: expected $TENANT_ID, got $env_tenant_id" >&2
    exit 1
  fi

  object_storage_prefix="$(load_env_value OBJECT_STORAGE_PREFIX)"
  object_storage_prefix="${object_storage_prefix#/}"
  object_storage_prefix="${object_storage_prefix%/}"
  if [[ "$object_storage_prefix" != "$TENANT_ID" ]]; then
    echo "OBJECT_STORAGE_PREFIX mismatch: expected $TENANT_ID/, got ${object_storage_prefix:-<empty>}" >&2
    exit 1
  fi

  if [[ "$STAGE" == "production" ]]; then
    local bad_patterns=("changeme" "no-key")
    for pattern in "${bad_patterns[@]}"; do
      if grep -q "$pattern" "$ENV_FILE"; then
        echo "Production env contains forbidden placeholder: $pattern" >&2
        exit 1
      fi
    done
    if grep -Eq "pk-lf-.*-local|sk-lf-.*-local" "$ENV_FILE"; then
      echo "Production env contains local Langfuse placeholder keys" >&2
      exit 1
    fi

    local debug_value
    debug_value="$(load_env_value DEBUG)"
    if [[ "$debug_value" == "true" ]]; then
      echo "Production env must not enable DEBUG" >&2
      exit 1
    fi

    local rag_query_api_keys
    rag_query_api_keys="$(load_env_value RAG_QUERY_API_KEYS)"
    if [[ -z "$rag_query_api_keys" ]]; then
      echo "Production env must set RAG_QUERY_API_KEYS for server-to-server /rag/query access" >&2
      exit 1
    fi

    local langfuse_public_key langfuse_secret_key
    langfuse_public_key="$(load_env_value LANGFUSE_PUBLIC_KEY)"
    langfuse_secret_key="$(load_env_value LANGFUSE_SECRET_KEY)"
    if [[ -z "$langfuse_public_key" || -z "$langfuse_secret_key" ]]; then
      echo "Production env must set tenant-specific LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY" >&2
      exit 1
    fi
  fi
}

compose_env() {
  COMMON_NETWORK_NAME="$COMMON_NETWORK_NAME" \
  TENANT_NETWORK_NAME="$TENANT_NETWORK_NAME" \
  TENANT_DATA_ROOT="$TENANT_DATA_ROOT" \
  TENANT_ID="$TENANT_ID" \
  TENANT_NAME="$TENANT_NAME" \
  "$@"
}

docker_compose() {
  local project_name="$1"
  local compose_file="$2"
  shift 2
  local args=(--project-name "$project_name")
  derive_public_auth_env
  resolve_common_env_file
  if [[ -f "$COMMON_ENV_FILE" ]]; then
    args+=(--env-file "$COMMON_ENV_FILE")
  fi
  if [[ -f "$ENV_FILE" ]]; then
    args+=(--env-file "$ENV_FILE")
  fi
  args+=(-f "$compose_file")
  if [[ "$compose_file" == "$APP_COMPOSE_FILE" ]]; then
    local app_compose_override_file app_compose_override_path
    app_compose_override_file="$(load_env_value APP_COMPOSE_OVERRIDE_FILE)"
    if [[ -n "$app_compose_override_file" ]]; then
      if [[ "$app_compose_override_file" == /* ]]; then
        app_compose_override_path="$app_compose_override_file"
      else
        app_compose_override_path="$PROJECT_ROOT/$app_compose_override_file"
      fi
      if [[ ! -f "$app_compose_override_path" ]]; then
        echo "App compose override file not found: $app_compose_override_path" >&2
        exit 1
      fi
      args+=(-f "$app_compose_override_path")
    fi
  fi
  (cd "$PROJECT_ROOT" && compose_env docker compose "${args[@]}" "$@")
}

docker_compose_with_services() {
  local project_name="$1"
  local compose_file="$2"
  shift 2

  if [[ ${#services[@]} -gt 0 ]]; then
    docker_compose "$project_name" "$compose_file" "$@" "${services[@]}"
  else
    docker_compose "$project_name" "$compose_file" "$@"
  fi
}

ensure_tenant_infra() {
  ensure_paths
  # app-infra is a separate Compose project: running ingest-worker cannot
  # start Redis/Qdrant or wait for them via the app's depends_on settings.
  if ! docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" \
    up -d --wait --wait-timeout 120; then
    echo "Failed to prepare healthy tenant infra: $APP_INFRA_PROJECT_NAME" >&2
    docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" ps >&2 || true
    docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" \
      logs --no-color --tail=50 redis qdrant >&2 || true
    return 1
  fi
}

is_infra_service() {
  case "$1" in
    redis|qdrant)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

require_running_container() {
  local container_name="$1"
  local hint="$2"
  local running
  running="$(docker inspect -f '{{.State.Running}}' "$container_name" 2>/dev/null || true)"
  if [[ "$running" != "true" ]]; then
    echo "Required container is not running: $container_name" >&2
    echo "$hint" >&2
    exit 1
  fi
}

require_common_infra() {
  local common_project_name="${COMMON_INFRA_PROJECT_NAME:-sc-common-infra}"
  require_running_container \
    "$common_project_name-rustfs-1" \
    "Start common infra first: scripts/compose/common-infra.sh up --stage $STAGE --env-file .env.common.example"
}

gateway_base_url() {
  local public_chat_host gateway_port
  public_chat_host="$(load_env_value PUBLIC_CHAT_HOST)"
  if [[ -n "$public_chat_host" ]]; then
    printf '%s\n' "${public_chat_host%/}"
    return
  fi
  gateway_port="$(load_env_value GATEWAY_PORT)"
  printf 'http://127.0.0.1:%s\n' "${gateway_port:-80}"
}

http_status() {
  local method="$1"
  local url="$2"
  shift 2
  curl -sS -o /dev/null -w '%{http_code}' -X "$method" "$@" "$url"
}

assert_http_status() {
  local expected="$1"
  local method="$2"
  local url="$3"
  shift 3
  local actual
  actual="$(http_status "$method" "$url" "$@")"
  if [[ "$actual" != "$expected" ]]; then
    echo "Health check failed: $method $url expected $expected, got $actual" >&2
    exit 1
  fi
  echo "OK $method $url -> $actual"
}

check_health() {
  local base_url
  base_url="$(gateway_base_url)"

  docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" ps
  docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" ps

  assert_http_status 200 GET "$base_url/health"
  assert_http_status 200 GET "$base_url/api/chat/health"
  assert_http_status 200 GET "$base_url/api/admin/health"
}

command="${1:-}"
TENANT_ALIAS="${2:-}"
if [[ $# -gt 0 ]]; then shift; fi
if [[ $# -gt 0 ]]; then shift; fi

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
    --common-env-file)
      COMMON_ENV_FILE="${2:-}"
      shift 2
      ;;
    --apply)
      RESET_APPLY="true"
      shift
      ;;
    --expected-host)
      RESET_EXPECTED_HOST="${2:-}"
      shift 2
      ;;
    --expected-documents)
      RESET_EXPECTED_DOCUMENTS="${2:-}"
      shift 2
      ;;
    --expected-chunks)
      RESET_EXPECTED_CHUNKS="${2:-}"
      shift 2
      ;;
    --expected-qdrant-points)
      RESET_EXPECTED_QDRANT_POINTS="${2:-}"
      shift 2
      ;;
    --expected-rustfs-objects)
      RESET_EXPECTED_RUSTFS_OBJECTS="${2:-}"
      shift 2
      ;;
    --confirm)
      RESET_CONFIRMATION="${2:-}"
      shift 2
      ;;
    --no-backup-acknowledged)
      RESET_NO_BACKUP_ACKNOWLEDGED="true"
      shift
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

if [[ -z "$TENANT_ALIAS" ]]; then
  echo "Tenant is required" >&2
  usage >&2
  exit 2
fi

resolve_tenant
resolve_env_file

case "$command" in
  validate-env)
    validate_env
    ;;
  up)
    validate_env
    ensure_tenant_infra
    docker_compose_with_services "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" up -d
    ;;
  down)
    docker_compose_with_services "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" down
    docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" down
    ;;
  restart|stop|start)
    validate_env
    if [[ ${#services[@]} -eq 1 ]] && is_infra_service "${services[0]}"; then
      docker_compose_with_services "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" "$command"
    else
      docker_compose_with_services "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" "$command"
    fi
    ;;
  ps)
    docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" ps
    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" ps
    ;;
  logs)
    extra=(-f --tail="${TAIL:-100}")
    if [[ ${#services[@]} -eq 1 ]] && is_infra_service "${services[0]}"; then
      docker_compose_with_services "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" logs "${extra[@]}"
    else
      docker_compose_with_services "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" logs "${extra[@]}"
    fi
    ;;
  build|pull)
    validate_env
    ensure_paths
    docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" "$command"
    docker_compose_with_services "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" "$command"
    ;;
  config)
    validate_env
    docker_compose "$APP_INFRA_PROJECT_NAME" "$APP_INFRA_COMPOSE_FILE" config
    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" config
    ;;
  migrate)
    validate_env
    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" run --rm chat-api alembic upgrade head
    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" run --rm admin-api alembic upgrade head
    ;;
  bootstrap)
    validate_env
    require_common_infra
    ensure_tenant_infra
    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" run --rm ingest-worker python -m app.cli.bootstrap_storage
    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" run --rm ingest-worker python -m app.cli.bootstrap_qdrant
    ;;
  reset-documents)
    validate_env
    ensure_paths
    require_common_infra

    reset_args=(
      --tenant-id "$TENANT_ID"
      --target-host "$(hostname -s)"
    )

    if [[ "$RESET_APPLY" == "true" ]]; then
      for writer in admin-api chat-api ingest-worker rag-worker; do
        writer_container="$APP_PROJECT_NAME-$writer-1"
        if [[ "$(docker inspect -f '{{.State.Running}}' "$writer_container" 2>/dev/null || true)" == "true" ]]; then
          echo "Document reset requires stopped writer: $writer_container" >&2
          echo "Stop admin-api, chat-api, ingest-worker, and rag-worker before --apply." >&2
          exit 1
        fi
      done

      reset_args+=(
        --apply
        --expected-host "$RESET_EXPECTED_HOST"
        --expected-documents "$RESET_EXPECTED_DOCUMENTS"
        --expected-chunks "$RESET_EXPECTED_CHUNKS"
        --expected-qdrant-points "$RESET_EXPECTED_QDRANT_POINTS"
        --expected-rustfs-objects "$RESET_EXPECTED_RUSTFS_OBJECTS"
        --confirm "$RESET_CONFIRMATION"
      )
      if [[ "$RESET_NO_BACKUP_ACKNOWLEDGED" == "true" ]]; then
        reset_args+=(--no-backup-acknowledged)
      fi
    fi

    docker_compose "$APP_PROJECT_NAME" "$APP_COMPOSE_FILE" run --rm -T \
      ingest-worker python - "${reset_args[@]}" \
      < "$SCRIPT_DIR/tenant-document-reset.py"
    ;;
  health)
    validate_env
    check_health
    ;;
  *)
    echo "Unknown command: $command" >&2
    usage >&2
    exit 2
    ;;
esac
