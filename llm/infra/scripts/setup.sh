#!/bin/bash
set -euo pipefail

# ============================================================
# LLM RAG System — 초기 설정 스크립트
# DB 마이그레이션, 초기 데이터 등
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "============================================"
echo " LLM RAG System — Setup"
echo "============================================"

# ----------------------------------------
# 1. 인프라 서비스 기동 대기
# ----------------------------------------
echo ""
echo "[1/4] Waiting for infrastructure services..."

wait_for_service() {
    local name=$1
    local host=$2
    local port=$3
    local max_wait=${4:-30}
    local count=0

    printf "  Waiting for %-12s (%s:%s) " "$name" "$host" "$port"
    while ! nc -z "$host" "$port" 2>/dev/null; do
        count=$((count + 1))
        if [ $count -ge $max_wait ]; then
            echo "TIMEOUT"
            return 1
        fi
        printf "."
        sleep 1
    done
    echo " OK"
}

source "$PROJECT_ROOT/.env" 2>/dev/null || true

wait_for_service "PostgreSQL" "${POSTGRES_HOST:-localhost}" "${POSTGRES_PORT:-5432}" 60
wait_for_service "Redis" "${REDIS_HOST:-localhost}" "${REDIS_PORT:-6379}" 30
wait_for_service "Qdrant" "${QDRANT_HOST:-localhost}" "${QDRANT_PORT:-6333}" 30

# ----------------------------------------
# 2. DB 마이그레이션
# ----------------------------------------
echo ""
echo "[2/4] Running database migrations..."

for svc in chat-api admin-api; do
    svc_dir="$PROJECT_ROOT/backend/$svc"
    if [ -f "$svc_dir/alembic.ini" ]; then
        echo "  Migrating: $svc"
        cd "$svc_dir"
        uv run alembic upgrade head 2>&1 | sed 's/^/    /'
    fi
done

# ----------------------------------------
# 3. Qdrant RAG 컬렉션 (rag-worker / ingest-worker 하이브리드 스키마)
# ----------------------------------------
echo ""
echo "[3/4] Bootstrap Qdrant hybrid collection (${QDRANT_COLLECTION:-rag_chunks})..."

# 최초 1회 실행 전용 스크립트(Python qdrant-client, sparse IDF 및 payload 인덱스 포함).
# Docker Compose 에서 호스트가 Qdrant에 직접 못 붙을 때 저장소 루트에서:
#   BOOTSTRAP_QDRANT_VIA_COMPOSE=1 infra/scripts/setup.sh
# 또는: infra/scripts/bootstrap_qdrant_collection.sh --compose
bash "$SCRIPT_DIR/bootstrap_qdrant_collection.sh"

# ----------------------------------------
# 4. 완료
# ----------------------------------------
echo ""
echo "============================================"
echo " Setup complete!"
echo "============================================"
