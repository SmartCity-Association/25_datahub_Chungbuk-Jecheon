# ============================================================
# Admin Service — FastAPI (:8003)
# ============================================================
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/

COPY common/ ./common/
COPY admin-api/pyproject.toml admin-api/uv.lock ./admin-api/
WORKDIR /app/admin-api
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY admin-api/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# ── Runtime ──────────────────────────────────────────────
FROM python:3.11-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

RUN addgroup --system --gid 1001 appuser && \
    adduser --system --uid 1001 --gid 1001 appuser

RUN mkdir -p /tmp/uploads && \
    chown -R appuser:appuser /tmp/uploads

WORKDIR /app/admin-api
COPY --from=builder --chown=appuser:appuser /app/common /app/common
COPY --from=builder --chown=appuser:appuser /app/admin-api /app/admin-api

ENV PATH="/app/admin-api/.venv/bin:$PATH" HOME=/tmp
USER appuser

EXPOSE 8003

HEALTHCHECK --interval=15s --timeout=5s --retries=3 --start-period=10s \
    CMD curl -f http://localhost:8003/health || exit 1

CMD ["gunicorn", "app.main:app", \
     "--bind", "0.0.0.0:8003", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--workers", "2", \
     "--max-requests", "2000", \
     "--max-requests-jitter", "200", \
     "--timeout", "120", \
     "--graceful-timeout", "30", \
     "--keep-alive", "5"]
