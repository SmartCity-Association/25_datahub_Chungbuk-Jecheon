# 빌드 & 재시작
#  docker compose -f docker-compose.app.yml build chat-api && docker compose -f docker-compose.app.yml up -d chat-api
# 백엔드 API만 새 env로 재생성 (인프라는 건드리지 않음)
# 저장소의 llm 디렉터리에서 실행합니다.
# docker compose --env-file .env.chungbuk.local \
#   -f docker-compose.app.yml -f docker-compose.dev-fe.yml \
#   up -d --force-recreate chat-api admin-api rag-worker ingest-worker flower
#!/usr/bin/env bash
# 로컬 프론트엔드 개발용 백엔드 스택 기동 스크립트
# 프론트(chatbot, admin-fe, gateway)는 제외하고 인프라 + API만 실행합니다.
#
# Usage:
#   scripts/compose/dev-fe.sh up
#   scripts/compose/dev-fe.sh down
#   scripts/compose/dev-fe.sh logs [service...]
#   scripts/compose/dev-fe.sh ps
#   scripts/compose/dev-fe.sh restart [service...]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

ENV_FILE="${PROJECT_ROOT}/.env.chungbuk.local"
COMPOSE_APP="${PROJECT_ROOT}/docker-compose.app.yml"
COMPOSE_DEV_FE="${PROJECT_ROOT}/docker-compose.dev-fe.yml"
COMMON_INFRA_SCRIPT="${SCRIPT_DIR}/common-infra.sh"
COMPOSE_APP_INFRA="${PROJECT_ROOT}/docker-compose.app-infra.yml"
APP_INFRA_PROJECT="sc-chungbuk-app-infra"

# 공통 인프라(postgres, rustfs)용 env 파일.
# 공통 인프라와 앱에 동일한 RustFS 자격 증명을 설정합니다.
# tenant.sh 가 안내하는 표준 경로와 같은 파일을 쓴다(tenant.sh 의 require_common_infra 안내문 참고).
COMMON_ENV_FILE="${PROJECT_ROOT}/.env.common.example"

# admin-api 인증은 항상 켠 상태로 사용합니다(중앙 SSO 로그인 → 서버 세션).
# 인증을 끄면 관리자 챗봇 토큰 발급(admin_id/role 검증)이 실패하므로 스크립트에서 덮어쓰지 않고
# .env.chungbuk.local 의 ADMIN_API_AUTH_ENABLED 값을 그대로 사용합니다.

# 프론트엔드 제외, 백엔드 서비스만 실행
BACKEND_SERVICES=(chat-api admin-api rag-worker ingest-worker flower)

usage() {
  cat <<USAGE
Usage: $(basename "$0") <command> [services...]

Commands:
  up       공통 인프라 + 백엔드 API 기동
  down     백엔드 API + 공통 인프라 중단
  build    백엔드 서비스 이미지 재빌드 (service 지정 가능)
  restart  백엔드 서비스 재시작 (service 지정 가능)
  logs     로그 출력 (service 지정 가능)
  ps       컨테이너 상태 확인


제외 서비스: chatbot, admin-fe, gateway (로컬에서 직접 실행)

Examples:
  $(basename "$0") up
  $(basename "$0") down
  $(basename "$0") build chat-api
  $(basename "$0") logs admin-api
  $(basename "$0") restart chat-api
USAGE
}

check_env_file() {
  if [[ ! -f "$ENV_FILE" ]]; then
    echo "env 파일이 없습니다: $ENV_FILE" >&2
    echo ".env.chungbuk.example 을 복사해 .env.chungbuk.local 을 생성해 주세요." >&2
    exit 1
  fi
}

docker_compose() {
  (cd "$PROJECT_ROOT" && docker compose \
    --env-file "$ENV_FILE" \
    -f "$COMPOSE_APP" \
    -f "$COMPOSE_DEV_FE" \
    "$@")
}

docker_compose_app_only() {
  (cd "$PROJECT_ROOT" && docker compose \
    --env-file "$ENV_FILE" \
    -f "$COMPOSE_APP" \
    "$@")
}

docker_compose_app_infra() {
  (cd "$PROJECT_ROOT" && \
    TENANT_NETWORK_NAME=sc-chungbuk-net \
    docker compose \
      --project-name "$APP_INFRA_PROJECT" \
      --env-file "$ENV_FILE" \
      -f "$COMPOSE_APP_INFRA" \
      "$@")
}

common_infra() {
  "$COMMON_INFRA_SCRIPT" "$1" --stage local --env-file "$COMMON_ENV_FILE"
}

run_migrations() {
  echo "==> [4/5] DB 마이그레이션 실행"
  docker_compose_app_only run --rm chat-api alembic upgrade head
  docker_compose_app_only run --rm admin-api alembic upgrade head
  echo "    마이그레이션 완료."
}

# RustFS 버킷과 Qdrant 컬렉션을 만든다. tenant.sh up 은 이미 이 단계를 갖고 있는데
# dev-fe.sh 에는 없어서, 새 환경에서는 버킷이 없어 문서 업로드·인벤토리가 실패했다.
run_bootstrap() {
  echo "==> [5/5] 스토리지·Qdrant 부트스트랩"
  docker_compose_app_only run --rm ingest-worker python -m app.cli.bootstrap_storage
  docker_compose_app_only run --rm ingest-worker python -m app.cli.bootstrap_qdrant
  echo "    부트스트랩 완료."
}

COMMAND="${1:-}"
shift || true
EXTRA_SERVICES=("$@")

if [[ -z "$COMMAND" || "$COMMAND" == "-h" || "$COMMAND" == "--help" ]]; then
  usage
  exit 0
fi

case "$COMMAND" in
  build)
    check_env_file
    if [[ ${#EXTRA_SERVICES[@]} -gt 0 ]]; then
      echo "==> 이미지 재빌드: ${EXTRA_SERVICES[*]}"
      docker_compose build "${EXTRA_SERVICES[@]}"
    else
      echo "==> 이미지 재빌드: ${BACKEND_SERVICES[*]}"
      docker_compose build "${BACKEND_SERVICES[@]}"
    fi
    echo "==> 재빌드 완료. 재시작하려면: $(basename "$0") restart [service...]"
    ;;
    
  up)
    check_env_file

    echo "==> [1/5] 공통 인프라 기동 (postgres, rustfs)"
    common_infra up

    echo "==> [2/5] 앱 인프라 기동 (redis, qdrant)"
    # 손상된 Redis AOF 파일이 남아있으면 컨테이너가 크래시하므로 사전 초기화
    REDIS_DATA_DIR="${PROJECT_ROOT}/infra/data/chungbuk/redis"
    if [[ -f "${REDIS_DATA_DIR}/appendonlydir/appendonly.aof.manifest" ]]; then
      manifest_files=$(grep -oP '(?<=file )\S+' "${REDIS_DATA_DIR}/appendonlydir/appendonly.aof.manifest" 2>/dev/null || true)
      for f in $manifest_files; do
        if [[ ! -f "${REDIS_DATA_DIR}/appendonlydir/${f}" ]]; then
          echo "    Redis AOF 데이터 손상 감지 — 초기화합니다."
          rm -rf "${REDIS_DATA_DIR:?}"/*
          break
        fi
      done
    fi
    docker_compose_app_infra up -d

    echo "==> [3/5] 백엔드 API 기동 (chat-api, admin-api, rag-worker, ingest-worker, flower)"
    docker_compose up -d "${BACKEND_SERVICES[@]}"

    run_migrations
    run_bootstrap

    echo ""
    echo "==> 기동 완료."
    echo "  chat-api  : http://localhost:8001"
    echo "  admin-api : http://localhost:8003"
    ;;

  down)
    check_env_file

    echo "==> [1/3] 백엔드 API 중단"
    docker_compose down

    echo "==> [2/3] 앱 인프라 중단"
    docker_compose_app_infra down

    echo "==> [3/3] 공통 인프라 중단"
    common_infra down
    ;;

  restart)
    check_env_file
    if [[ ${#EXTRA_SERVICES[@]} -gt 0 ]]; then
      docker_compose restart "${EXTRA_SERVICES[@]}"
    else
      docker_compose restart "${BACKEND_SERVICES[@]}"
    fi
    ;;

  logs)
    check_env_file
    if [[ ${#EXTRA_SERVICES[@]} -gt 0 ]]; then
      docker_compose logs -f --tail="${TAIL:-100}" "${EXTRA_SERVICES[@]}"
    else
      docker_compose logs -f --tail="${TAIL:-100}" "${BACKEND_SERVICES[@]}"
    fi
    ;;

  ps)
    check_env_file
    docker_compose ps
    ;;

  *)
    echo "알 수 없는 명령어: $COMMAND" >&2
    usage >&2
    exit 2
    ;;
esac
