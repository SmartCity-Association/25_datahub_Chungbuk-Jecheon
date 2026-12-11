#!/bin/bash

# ============================================================
# LLM RAG System — 전체 서비스 헬스체크
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

source "$PROJECT_ROOT/.env" 2>/dev/null || true

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

FAILED=0

check_http() {
    local name=$1
    local url=$2
    local timeout=${3:-5}

    printf "  %-25s " "$name"
    if curl -sf --max-time "$timeout" "$url" > /dev/null 2>&1; then
        echo -e "${GREEN}OK${NC}"
    else
        echo -e "${RED}FAIL${NC}  ($url)"
        FAILED=$((FAILED + 1))
    fi
}

check_tcp() {
    local name=$1
    local host=$2
    local port=$3

    printf "  %-25s " "$name"
    if nc -z -w3 "$host" "$port" 2>/dev/null; then
        echo -e "${GREEN}OK${NC}"
    else
        echo -e "${RED}FAIL${NC}  ($host:$port)"
        FAILED=$((FAILED + 1))
    fi
}

echo "============================================"
echo " LLM RAG System — Health Check"
echo " $(date)"
echo "============================================"

echo ""
echo "Infrastructure:"
check_tcp  "PostgreSQL"        "${POSTGRES_HOST:-localhost}"  "${POSTGRES_PORT:-5432}"
check_tcp  "Redis"             "${REDIS_HOST:-localhost}"     "${REDIS_PORT:-6379}"
check_tcp  "Qdrant"            "${QDRANT_HOST:-localhost}"    "${QDRANT_PORT:-6333}"

GATEWAY_URL="http://localhost:${GATEWAY_PORT:-80}"

echo ""
echo "Backend Services (via gateway):"
check_http "Chat API"           "${GATEWAY_URL}/api/chat/health"
check_http "Admin API"          "${GATEWAY_URL}/api/admin/health"

echo ""
echo "AI Engines:"
check_http "LLM Engine (:8080)" "http://localhost:${LLM_ENGINE_PORT:-8080}/health" 10
check_http "Embedding (:8006)"  "http://localhost:${EMBEDDING_ENGINE_PORT:-8006}/health" 10
check_http "Reranker (:8007)"   "http://localhost:${SEARCH_ENGINE_PORT:-8007}/health" 10

echo ""
echo "Gateway:"
check_http "Nginx (:80)"        "http://localhost/health"

echo ""
echo "============================================"
if [ $FAILED -eq 0 ]; then
    echo -e " Result: ${GREEN}All services healthy${NC}"
else
    echo -e " Result: ${RED}$FAILED service(s) down${NC}"
fi
echo "============================================"

exit $FAILED
