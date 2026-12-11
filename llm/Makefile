# ============================================================
# LLM RAG System — Development Commands
# ============================================================
.PHONY: help data-dirs network up up-all down down-all logs build lint migrate clean \
	infra-up infra-down app-up app-down langfuse-up langfuse-down \
	obs-up obs-down logs-app logs-infra logs-obs \
	restart restart-workers logs-workers flower fmt install

NET := smartcity-net
COMPOSE_SCRIPTS := scripts/compose

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# Docker bind mounts require host paths to exist first.
data-dirs: ## Create host directories for Compose bind mounts
	mkdir -p \
		infra/data/postgres/data \
		infra/data/postgres/init \
		infra/data/redis/data \
		infra/data/qdrant/storage \
		infra/data/rustfs \
		infra/data/langfuse/postgres \
		infra/data/langfuse/clickhouse/data \
		infra/data/langfuse/clickhouse/logs \
		infra/data/langfuse/redis \
		infra/data/langfuse/minio \
		infra/data/observability/grafana \
		infra/data/observability/loki \
		infra/data/observability/prometheus \
		infra/data/eval

network: data-dirs ## Create shared Docker network (smartcity-net)
	docker network create $(NET) 2>/dev/null || true

# ── Docker (split stacks) ───────────────────────────────────
# Compose files define explicit project names: app-infra, app,
# langfuse, o11y, eval. Run them as separate stacks so
# --remove-orphans never removes containers from another stack.
up: infra-up app-up ## Start infra + app

up-all: ## Start infra + langfuse + observability + app
	$(COMPOSE_SCRIPTS)/all.sh up

down: app-down infra-down ## Stop infra + app (keeps network). Use down-all if you used up-all.

down-all: ## Stop app + observability + langfuse + infra
	$(COMPOSE_SCRIPTS)/all.sh down

infra-up: network ## Postgres / Redis / Qdrant / RustFS only
	$(COMPOSE_SCRIPTS)/infra.sh up

infra-down: ## Stop infra stack
	$(COMPOSE_SCRIPTS)/infra.sh down

app-up: network ## Application stack only (expects infra reachable on smartcity-net)
	$(COMPOSE_SCRIPTS)/app.sh up

app-down: ## Stop application stack
	$(COMPOSE_SCRIPTS)/app.sh down

langfuse-up: network ## Langfuse self-hosted stack
	$(COMPOSE_SCRIPTS)/langfuse.sh up

langfuse-down: ## Stop Langfuse stack
	$(COMPOSE_SCRIPTS)/langfuse.sh down

obs-up: network ## Grafana / Loki / Prometheus / OTel Collector
	$(COMPOSE_SCRIPTS)/o11y.sh up --remove-orphans

obs-down: ## Stop observability stack
	$(COMPOSE_SCRIPTS)/o11y.sh down

logs: logs-app ## Tail app logs. Use logs-infra/logs-obs for other stacks.

logs-app: ## Tail logs for app stack only
	$(COMPOSE_SCRIPTS)/app.sh logs

logs-infra: ## Tail logs for infra stack only
	$(COMPOSE_SCRIPTS)/infra.sh logs

logs-obs: ## Tail logs for observability stack
	$(COMPOSE_SCRIPTS)/o11y.sh logs

logs-workers: ## Tail logs for worker services only
	$(COMPOSE_SCRIPTS)/app.sh logs rag-worker ingest-worker

build: network ## Build images declared in the app stack
	$(COMPOSE_SCRIPTS)/app.sh build

restart: ## Restart all backend services and workers
	$(COMPOSE_SCRIPTS)/app.sh restart chat-api admin-api rag-worker ingest-worker

restart-workers: ## Restart worker services only
	$(COMPOSE_SCRIPTS)/app.sh restart rag-worker ingest-worker

# ── Database ──────────────────────────────────────────────
migrate-chat: ## Run chat-api Alembic migrations
	cd backend/chat-api && uv run alembic upgrade head

migrate-admin: ## Run admin-api Alembic migrations
	cd backend/admin-api && uv run alembic upgrade head

migrate: migrate-chat migrate-admin ## Run all migrations

# ── Linting ───────────────────────────────────────────────
lint-chat: ## Lint chat-api
	cd backend/chat-api && uv run ruff check . && uv run ruff format --check .

lint-admin: ## Lint admin-api
	cd backend/admin-api && uv run ruff check . && uv run ruff format --check .

lint-workers: ## Lint worker services
	cd backend/rag-worker && uv run ruff check . && uv run ruff format --check .
	cd backend/ingest-worker && uv run ruff check . && uv run ruff format --check .

lint: lint-chat lint-admin lint-workers ## Lint all backend services

fmt: ## Auto-format all backend code
	cd backend/chat-api && uv run ruff format . && uv run ruff check --fix .
	cd backend/admin-api && uv run ruff format . && uv run ruff check --fix .
	cd backend/rag-worker && uv run ruff format . && uv run ruff check --fix .
	cd backend/ingest-worker && uv run ruff format . && uv run ruff check --fix .

# ── Install ───────────────────────────────────────────────
install-backend: ## Install all backend dependencies (dev)
	cd backend/chat-api && uv sync
	cd backend/admin-api && uv sync
	cd backend/rag-worker && uv sync
	cd backend/ingest-worker && uv sync

install-frontend: ## Install frontend dependencies
	cd frontend && yarn install

install: install-backend install-frontend ## Install all dependencies

# ── Monitoring ────────────────────────────────────────────
flower: ## Open Flower dashboard (Celery monitoring)
	@echo "Flower: http://localhost:5565"
	@open http://localhost:5565 2>/dev/null || true

# ── Cleanup ───────────────────────────────────────────────
clean: ## Remove stacks (named volumes removed only if `-v` is passed intentionally)
	-$(APP) down
	-$(INFRA) down
	-$(LANGFUSE) down
	-$(OBS) down
	docker system prune -f

clean-data: ## Reset all stack data (DESTRUCTIVE)
	@echo "WARNING: This will delete local Docker volume data directories!"
	@read -p "Are you sure? [y/N] " confirm && [ "$$confirm" = "y" ] || exit 1
	rm -rf infra/data/postgres/data/*
	rm -rf infra/data/qdrant/storage/*
	rm -rf infra/data/redis/data/*
	rm -rf infra/data/rustfs/*
	rm -rf infra/data/langfuse/*
	rm -rf infra/data/observability/*
	rm -rf infra/data/eval/*
