#!/bin/bash
set -euo pipefail

# ============================================================
# LLM RAG System — 로그 아카이브
# 각 서비스 로그를 일별 gzip 압축 보관, 90일 초과 자동 삭제
# ============================================================
# crontab 예시 (매일 새벽 2시):
#   0 2 * * * /path/to/infra/scripts/archive-logs.sh
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
LOG_DIR="$PROJECT_ROOT/infra/logs"
RETENTION_DAYS=90

TODAY=$(date +%Y%m%d)
ARCHIVE_DIR="$LOG_DIR/$TODAY"

SERVICES=(postgres redis qdrant rustfs gateway chatbot admin-fe chat-api admin-api rag-worker ingest-worker flower)

mkdir -p "$ARCHIVE_DIR"

COMPOSE_FILES=( -f "$PROJECT_ROOT/docker-compose.infra.yml" -f "$PROJECT_ROOT/docker-compose.app.yml" )

echo "============================================"
echo " LLM RAG System — Log Archive"
echo " Date: $(date)"
echo " Output: $ARCHIVE_DIR"
echo "============================================"

ARCHIVED=0
FAILED=0

for svc in "${SERVICES[@]}"; do
    printf "  %-20s " "$svc"

    if docker compose "${COMPOSE_FILES[@]}" \
        logs --no-color --no-log-prefix "$svc" 2>/dev/null \
        | gzip > "$ARCHIVE_DIR/${svc}.log.gz"; then

        SIZE=$(du -h "$ARCHIVE_DIR/${svc}.log.gz" | cut -f1)
        echo "OK  ($SIZE)"
        ARCHIVED=$((ARCHIVED + 1))
    else
        echo "SKIP (not running)"
        rm -f "$ARCHIVE_DIR/${svc}.log.gz"
        FAILED=$((FAILED + 1))
    fi
done

# ── 오래된 아카이브 삭제 ─────────────────────────────────
echo ""
echo "Cleaning archives older than ${RETENTION_DAYS} days..."
DELETED=0
if [ -d "$LOG_DIR" ]; then
    while IFS= read -r old_dir; do
        rm -rf "$old_dir"
        echo "  Deleted: $(basename "$old_dir")"
        DELETED=$((DELETED + 1))
    done < <(find "$LOG_DIR" -maxdepth 1 -type d -name '[0-9]*' -mtime +${RETENTION_DAYS} 2>/dev/null)
fi

echo ""
echo "============================================"
echo " Archive: $ARCHIVED service(s), $FAILED skipped"
echo " Cleaned: $DELETED old archive(s)"
echo " Total size: $(du -sh "$LOG_DIR" 2>/dev/null | cut -f1 || echo '0')"
echo "============================================"
