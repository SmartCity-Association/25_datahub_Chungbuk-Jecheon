#!/bin/sh
# ============================================================
# chat-api container entrypoint
#
# Applies database migrations BEFORE starting application
# workers. Safe under multi-replica boot: alembic acquires a
# row-level lock on alembic_version, so concurrent runners
# converge to a no-op after the first one finishes.
# ============================================================
set -e

export PROMETHEUS_MULTIPROC_DIR="${PROMETHEUS_MULTIPROC_DIR:-/tmp/prometheus-multiproc}"
rm -rf "$PROMETHEUS_MULTIPROC_DIR"
mkdir -p "$PROMETHEUS_MULTIPROC_DIR"

echo "[entrypoint] alembic upgrade head ..."
alembic upgrade head

echo "[entrypoint] starting: $*"
exec "$@"
