#!/bin/bash
set -euo pipefail

# ============================================================
# LLM RAG System — 설치 스크립트
# 온라인 환경에서 실행: Docker 이미지 빌드 + 의존성 설치
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

echo "============================================"
echo " LLM RAG System — Install"
echo "============================================"
echo "Project root: $PROJECT_ROOT"
echo ""

# .env 확인
if [ ! -f "$PROJECT_ROOT/.env" ]; then
    echo "[WARN] .env not found. Copying from .env.example..."
    cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
    echo "[INFO] Please edit .env before starting services."
fi

# Docker 확인
if ! command -v docker &> /dev/null; then
    echo "[ERROR] Docker is not installed."
    exit 1
fi

if ! command -v docker compose &> /dev/null; then
    echo "[ERROR] Docker Compose (v2) is not installed."
    exit 1
fi

echo ""
echo "[1/3] Building Docker images..."
cd "$PROJECT_ROOT"
docker compose build

echo ""
echo "[2/3] Pulling external images..."
docker compose pull postgres redis qdrant

echo ""
echo "[3/3] Creating data directories..."
mkdir -p "$PROJECT_ROOT/infra/data/postgres/data"
mkdir -p "$PROJECT_ROOT/infra/data/redis/data"
mkdir -p "$PROJECT_ROOT/infra/data/qdrant/storage"

echo ""
echo "============================================"
echo " Install complete!"
echo " Run: docker compose up -d"
echo "============================================"
