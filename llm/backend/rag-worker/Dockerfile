# ============================================================
# RAG Worker — Celery
#
# NOTE (Plan 012): build context must be `backend/` (not
# `backend/rag-worker/`) because we need access to the sibling
# `common/` package which is referenced as a path-editable
# dependency in pyproject.toml. See docker-compose.app.yml:
#   build.context: ./backend
#   build.dockerfile: rag-worker/Dockerfile
# ============================================================
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/

# Shared library — must exist before rag-worker dependency resolution
COPY common/ ./common/

# Dependency manifests first → cache optimisation
COPY rag-worker/pyproject.toml rag-worker/uv.lock ./rag-worker/
WORKDIR /app/rag-worker
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

# Service source
COPY rag-worker/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# ── Runtime ──────────────────────────────────────────────
FROM python:3.11-slim

RUN addgroup --system --gid 1001 appuser && \
    adduser --system --uid 1001 --gid 1001 appuser

WORKDIR /app/rag-worker
# Copy both the rag-worker project (with its .venv) and the sibling
# common/ package so that editable path imports resolve at runtime.
COPY --from=builder --chown=appuser:appuser /app/common /app/common
COPY --from=builder --chown=appuser:appuser /app/rag-worker /app/rag-worker

ENV PATH="/app/rag-worker/.venv/bin:$PATH" HOME=/tmp
ARG OFFLINE_ASSETS=false
ENV FASTEMBED_CACHE_PATH=/opt/smartcity/assets/fastembed
RUN mkdir -p "$FASTEMBED_CACHE_PATH" && chown -R appuser:appuser /opt/smartcity/assets
USER appuser

RUN if [ "$OFFLINE_ASSETS" = true ]; then python -m common.offline_assets prepare; \
    elif [ "$OFFLINE_ASSETS" != false ]; then exit 1; fi
RUN --network=none if [ "$OFFLINE_ASSETS" = true ]; then \
    HF_HUB_OFFLINE=1 python -m common.offline_assets check; fi

CMD celery -A app.celery_app:celery worker \
    --queues "${RAG_QUEUE_NAME:-rag}" \
    --hostname "rag-worker@%h" \
    --events \
    --concurrency 2 \
    --loglevel info \
    --max-tasks-per-child 500
