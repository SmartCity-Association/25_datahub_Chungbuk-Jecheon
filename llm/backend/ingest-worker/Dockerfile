# ============================================================
# 인제스트 워커 Celery 이미지
# ============================================================
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/

COPY common/ ./common/
COPY ingest-worker/pyproject.toml ingest-worker/uv.lock ./ingest-worker/
WORKDIR /app/ingest-worker
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

COPY ingest-worker/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

FROM node:20-bookworm-slim AS kordoc-deps
WORKDIR /app/kordoc_runner
COPY ingest-worker/kordoc_runner/package.json ingest-worker/kordoc_runner/package-lock.json ./
# RL-121 uses Kordoc text/table parsing only; omit optional formula/image OCR deps.
RUN npm ci --omit=dev --omit=optional --no-audit --no-fund

FROM node:20-bookworm-slim AS node-runtime

# ── 런타임 이미지 ─────────────────────────────────────────
FROM python:3.11-slim

# DOC processing is paused; keep its parser code, but do not install catdoc.
# Legacy apt dependency: catdoc
# libgl1/libglib2.0-0: docling이 설치하는 rapidocr(OCR 백엔드 — 런타임에는 do_ocr=False라
# 안 쓰지만 import는 됨, pdf_parser.py 참고)가 전이 의존성으로 끌고 오는 opencv-python
# (GUI 빌드)이 import 시점에 Qt5/X11 공유 라이브러리를 요구한다. python:3.11-slim
# 기본 이미지엔 이게 없어서 죽는다(직접 재현 확인):
#   - libgl1/libglib2.0-0 둘 다 없으면: "ImportError: libxcb.so.1: cannot open shared
#     object file"
#   - libgl1만 있고 libglib2.0-0가 없으면: "ImportError: libgthread-2.0.so.0: cannot
#     open shared object file" — 즉 각각 다른 누락 라이브러리를 채워서 둘 다 필요함.
# GUI를 실제로 쓰진 않지만, apt 의존성 체인으로 libxcb1/libx11-6 등이 (Recommends가
# 아니라 libgl1의 hard Depends로) 함께 설치되어 import만 통과시키면 된다.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        curl \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

RUN addgroup --system --gid 1001 appuser && \
    adduser --system --uid 1001 --gid 1001 appuser

RUN mkdir -p /tmp/uploads && \
    chown -R appuser:appuser /tmp/uploads

WORKDIR /app/ingest-worker
COPY --from=builder --chown=appuser:appuser /app/common /app/common
COPY --from=builder --chown=appuser:appuser /app/ingest-worker /app/ingest-worker
COPY --from=node-runtime /usr/local /usr/local
COPY --from=kordoc-deps --chown=appuser:appuser /app/kordoc_runner/node_modules /app/ingest-worker/kordoc_runner/node_modules

ENV PATH="/app/ingest-worker/.venv/bin:$PATH" HOME=/tmp

# docker-compose.app.yml의 cpus: "1.0" 한도는 CFS quota 방식이라 컨테이너 안에서
# os.cpu_count()는 여전히 호스트의 전체 코어 수를 그대로 보고한다(실측 확인: --cpus=1.0
# 으로 제한해도 16코어 호스트에서 os.cpu_count()==16). torch/MKL/OpenMP는 기본적으로
# 이 값을 기준으로 스레드 풀 크기를 정하기 때문에, 실제로는 1 CPU 분량만 쓸 수 있는데
# 수십 개 스레드를 만들어 서로 경합하게 된다 — docling 문서 처리가 매번 느리고(문서당
# 30초+) 스레드마다 별도 스크래치 버퍼를 할당하는 BLAS 계열 특성상 메모리도 더 쓰는
# 원인 중 하나로 보인다(OOM/SIGKILL 조사 참고). CPU 한도(1.0)에 맞춰 스레드 수를
# 강제로 제한한다.
ENV OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1

ARG OFFLINE_ASSETS=false
ENV FASTEMBED_CACHE_PATH=/opt/smartcity/assets/fastembed
RUN mkdir -p "$FASTEMBED_CACHE_PATH" /opt/smartcity/assets/docling && \
    chown -R appuser:appuser /opt/smartcity/assets
USER appuser

RUN if [ "$OFFLINE_ASSETS" = true ]; then python -m common.offline_assets prepare --docling; \
    elif [ "$OFFLINE_ASSETS" != false ]; then exit 1; fi
RUN --network=none if [ "$OFFLINE_ASSETS" = true ]; then \
    HF_HUB_OFFLINE=1 python -m common.offline_assets check --docling; fi

# concurrency 1: docling의 테이블 구조 인식 모델(transformers/torch 기반)이 프로세스당
# 상당한 메모리를 쓴다. concurrency 2였을 때 두 자식 프로세스가 동시에 docling을 돌리다
# 2G 메모리 한도를 넘겨 실제로 SIGKILL(OOMKilled)이 발생했다(WorkerLostError: Worker
# exited prematurely: signal 9). 이전에 pymupdf4llm의 ONNX 레이아웃 모델 때문에 같은
# 이유로 낮췄던 이력도 있음 — 처리량보다 안정성을 우선해 문서를 한 번에 하나씩 순차
# 처리하도록 낮춤 — docker-compose.app.yml의 memory 한도 상향과 함께 적용.
CMD celery -A app.celery_app:celery worker \
    --queues "${INGEST_QUEUE_NAME:-ingest}" \
    --hostname "ingest-worker@%h" \
    --events \
    --concurrency 1 \
    --loglevel info \
    --max-tasks-per-child 200
