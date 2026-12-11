# ============================================================
# Chat Service — FastAPI (:8001)
#
# NOTE: build context must be `backend/` (not `backend/chat-api/`)
# because we need access to the sibling `common/` package which is
# referenced as a path-editable dependency in pyproject.toml.
# See docker-compose.app.yml: build.context: ./backend
# ============================================================
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/

# Shared library — must exist before chat-api dependency resolution
COPY common/ ./common/

# Dependency manifests first → cache optimisation
COPY chat-api/pyproject.toml chat-api/uv.lock ./chat-api/
WORKDIR /app/chat-api
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

# Service source
COPY chat-api/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# ── Runtime ──────────────────────────────────────────────
FROM python:3.11-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

RUN addgroup --system --gid 1001 appuser && \
    adduser --system --uid 1001 --gid 1001 appuser

WORKDIR /app/chat-api
# Copy both the chat-api project (with its .venv) and the sibling common/
# package so that editable path imports continue to resolve at runtime.
COPY --from=builder --chown=appuser:appuser /app/common /app/common
COPY --from=builder --chown=appuser:appuser /app/chat-api /app/chat-api

ENV PATH="/app/chat-api/.venv/bin:$PATH" HOME=/tmp
USER appuser

EXPOSE 8001

HEALTHCHECK --interval=15s --timeout=5s --retries=3 --start-period=20s \
    CMD curl -f http://localhost:8001/health || exit 1

# entrypoint.sh runs `alembic upgrade head` then exec's CMD (Plan 004 D-6).
ENTRYPOINT ["/app/chat-api/entrypoint.sh"]
CMD ["gunicorn", "app.main:app", \
     "--config", "gunicorn_conf.py", \
     "--bind", "0.0.0.0:8001", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--workers", "4", \
     "--max-requests", "2000", \
     "--max-requests-jitter", "200", \
     "--timeout", "120", \
     "--graceful-timeout", "30", \
     "--keep-alive", "5"]
