#!/bin/bash
set -euo pipefail

# ============================================================
# LLM RAG System — 복원 스크립트
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

source "$PROJECT_ROOT/.env" 2>/dev/null || true

if [ -z "${1:-}" ]; then
    echo "Usage: $0 <backup_directory>"
    echo ""
    echo "Available backups:"
    ls -d "$PROJECT_ROOT/infra/backups"/*/ 2>/dev/null | while read -r dir; do
        echo "  $(basename "$dir")"
    done
    exit 1
fi

BACKUP_DIR="$1"
if [ ! -d "$BACKUP_DIR" ]; then
    BACKUP_DIR="$PROJECT_ROOT/infra/backups/$1"
fi

if [ ! -d "$BACKUP_DIR" ]; then
    echo "[ERROR] Backup directory not found: $BACKUP_DIR"
    exit 1
fi

echo "============================================"
echo " LLM RAG System — Restore"
echo " Source: $BACKUP_DIR"
echo "============================================"

read -p "This will overwrite current data. Continue? [y/N] " confirm
if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
    echo "Aborted."
    exit 0
fi

# ----------------------------------------
# 1. PostgreSQL
# ----------------------------------------
if [ -f "$BACKUP_DIR/postgres.dump" ]; then
    echo ""
    echo "[1/2] Restoring PostgreSQL..."
    PGPASSWORD="${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD}" pg_restore \
        -h "${POSTGRES_HOST:-localhost}" \
        -p "${POSTGRES_PORT:-5432}" \
        -U "${POSTGRES_USER:-llm_user}" \
        -d "${POSTGRES_DB:-llm_rag}" \
        --clean --if-exists \
        "$BACKUP_DIR/postgres.dump" \
        2>&1 && echo "  OK" || echo "  Completed with warnings"
else
    echo "[1/2] No PostgreSQL dump found. Skipping."
fi

# ----------------------------------------
# 2. Redis
# ----------------------------------------
if [ -f "$BACKUP_DIR/redis.rdb" ]; then
    echo ""
    echo "[2/2] Redis RDB file found at: $BACKUP_DIR/redis.rdb"
    echo "  To restore: stop Redis → copy redis.rdb to data dir → start Redis"
else
    echo "[2/2] No Redis dump found. Skipping."
fi

echo ""
echo "============================================"
echo " Restore complete!"
echo "============================================"
