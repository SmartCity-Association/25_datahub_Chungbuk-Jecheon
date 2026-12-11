#!/usr/bin/env bash
# ============================================================
# Qdrant hybrid 컬렉션 최초 1회 부트스트랩 (dense + sparse)
#
# ingest-worker 와 동일한 스키마로 QDRANT_COLLECTION 을 생성합니다.
# Celery 워커에서는 실행하지 않고, 최초 구축 또는 컬렉션 신규 전환 시
# 운영자가 수동으로 1번 실행합니다.
#
# 로컬(호스트에 uv 설치):
#   ./infra/scripts/bootstrap_qdrant_collection.sh
#   QDRANT_HOST=localhost ./infra/scripts/bootstrap_qdrant_collection.sh
#
# Docker Compose (Qdrant 가 compose 네트워크 안일 때 호스트에서는 qdrant
# 접속이 안 되므로 ingest-worker 컨테이너 안에서 실행):
#   BOOTSTRAP_QDRANT_VIA_COMPOSE=1 docker compose --project-dir . run --rm \\
#       --no-deps ingest-worker \\
#       uv run python -m app.cli.bootstrap_qdrant
#
# 같은 compose 한 줄만 쓰고 싶다면:
#   ./infra/scripts/bootstrap_qdrant_collection.sh --compose
# ============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
INGEST_DIR="$PROJECT_ROOT/backend/ingest-worker"

compose_run() {
  cd "$PROJECT_ROOT"
  docker compose run --rm --no-deps ingest-worker uv run python -m app.cli.bootstrap_qdrant "$@"
}

local_run() {
  set +u
  [ -f "$PROJECT_ROOT/.env" ] && set -a && source "$PROJECT_ROOT/.env" && set +a
  [ -f "$INGEST_DIR/.env" ] && set -a && source "$INGEST_DIR/.env" && set +a
  set -u
  # Use ingest-worker's uv project / .venv; drop outer venv so uv does not warn.
  exec env -u VIRTUAL_ENV uv run --directory "$INGEST_DIR" python -m app.cli.bootstrap_qdrant "$@"
}

if [ "${1:-}" = "--compose" ]; then
  shift
  compose_run "$@"
elif [ "${BOOTSTRAP_QDRANT_VIA_COMPOSE:-0}" = "1" ]; then
  compose_run "$@"
else
  local_run "$@"
fi
