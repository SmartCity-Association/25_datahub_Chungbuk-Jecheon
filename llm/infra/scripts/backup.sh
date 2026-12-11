#!/bin/bash
set -euo pipefail

# ============================================================
# LLM RAG System — 백업 스크립트
# PostgreSQL, Qdrant 스냅샷, Redis 덤프
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
BACKUP_DIR="$PROJECT_ROOT/infra/backups/$(date +%Y%m%d_%H%M%S)"

source "$PROJECT_ROOT/.env" 2>/dev/null || true

mkdir -p "$BACKUP_DIR"

echo "============================================"
echo " LLM RAG System — Backup"
echo " Output: $BACKUP_DIR"
echo "============================================"

# ----------------------------------------
# 1. PostgreSQL
# ----------------------------------------
echo ""
echo "[1/3] Backing up PostgreSQL..."
PGPASSWORD="${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD}" pg_dump \
    -h "${POSTGRES_HOST:-localhost}" \
    -p "${POSTGRES_PORT:-5432}" \
    -U "${POSTGRES_USER:-llm_user}" \
    -d "${POSTGRES_DB:-llm_rag}" \
    -F custom \
    -f "$BACKUP_DIR/postgres.dump" \
    2>&1 && echo "  OK: postgres.dump" || echo "  FAILED"

# ----------------------------------------
# 2. Qdrant snapshot
# ----------------------------------------
echo ""
echo "[2/3] Backing up Qdrant..."
QDRANT_URL="http://${QDRANT_HOST:-localhost}:${QDRANT_PORT:-6333}"

for collection in documents; do
    echo "  Snapshot: $collection"
    curl -s -X POST "$QDRANT_URL/collections/$collection/snapshots" \
        -o "$BACKUP_DIR/qdrant_${collection}_snapshot.json" \
        2>&1 || echo "  FAILED: $collection"
done

# ----------------------------------------
# 3. Redis
# ----------------------------------------
echo ""
echo "[3/3] Backing up Redis..."
redis-cli -h "${REDIS_HOST:-localhost}" -p "${REDIS_PORT:-6379}" \
    ${REDIS_PASSWORD:+-a "$REDIS_PASSWORD"} \
    --rdb "$BACKUP_DIR/redis.rdb" \
    2>&1 && echo "  OK: redis.rdb" || echo "  FAILED (or no data)"

# ----------------------------------------
# Summary
# ----------------------------------------
echo ""
echo "============================================"
echo " Backup complete!"
echo " Location: $BACKUP_DIR"
echo " Size: $(du -sh "$BACKUP_DIR" | cut -f1)"
echo "============================================"
