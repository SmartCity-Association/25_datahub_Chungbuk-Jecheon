#!/bin/bash

ENGINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL_ROOT="${MODEL_ROOT:-$ENGINE_DIR/../models}"
MODEL_BASE="${MODEL_BASE:-$MODEL_ROOT/llm}"
MODEL_NAME="${MODEL_NAME:-$MODEL_BASE/gemma-4-26B-A4B-it-AWQ-4bit}"
SERVED_MODEL_NAME="${SERVED_MODEL_NAME:-llm-model}"
PORT="${PORT:-8110}"
LOG_FILE="/tmp/vllm-llm.log"
PID_FILE="/tmp/vllm-llm.pid"
# Model-specific values take precedence over the legacy single-engine GPU override.
GPU="${GPU:-0,1}"
GPU="${LLM_GPU:-$GPU}"
VLLM_BIN="${VLLM_BIN:-vllm}"

GPU_MEMORY_UTILIZATION="${GPU_MEMORY_UTILIZATION:-0.75}"
GPU_MEMORY_UTILIZATION="${LLM_GPU_MEMORY_UTILIZATION:-$GPU_MEMORY_UTILIZATION}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-131072}"
MAX_MODEL_LEN="${LLM_MAX_MODEL_LEN:-$MAX_MODEL_LEN}"
# A single-device override also works on development hosts.
IFS=',' read -r -a GPU_DEVICES <<< "$GPU"
TENSOR_PARALLEL_SIZE="${LLM_TENSOR_PARALLEL_SIZE:-${#GPU_DEVICES[@]}}"
if [[ "${1:-}" == start || "${1:-}" == restart ]]; then
  if ! [[ "$TENSOR_PARALLEL_SIZE" =~ ^[1-9][0-9]*$ ]] || (( TENSOR_PARALLEL_SIZE > ${#GPU_DEVICES[@]} )); then
    echo "LLM_TENSOR_PARALLEL_SIZE must be a positive integer no greater than the number of visible GPUs ($GPU)." >&2
    exit 1
  fi
fi
VLLM_EXTRA_ARGS="${VLLM_EXTRA_ARGS:-}"
VLLM_EXTRA_ARGV=()
if [ -n "$VLLM_EXTRA_ARGS" ]; then
  # shellcheck disable=SC2206
  VLLM_EXTRA_ARGV=($VLLM_EXTRA_ARGS)
fi

# Defaults: P2P disabled, FlashInfer sampler disabled. Override from outside if needed.
NCCL_P2P_DISABLE="${NCCL_P2P_DISABLE:-1}"
VLLM_USE_FLASHINFER_SAMPLER="${VLLM_USE_FLASHINFER_SAMPLER:-0}"

VLLM_ENV_ARGV=(
  CUDA_DEVICE_ORDER=PCI_BUS_ID
  CUDA_VISIBLE_DEVICES=$GPU
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
  NCCL_P2P_DISABLE=$NCCL_P2P_DISABLE
  VLLM_USE_FLASHINFER_SAMPLER=$VLLM_USE_FLASHINFER_SAMPLER
)

VLLM_HANG_FIX_ARGV=()

if [[ "$TENSOR_PARALLEL_SIZE" =~ ^[1-9][0-9]*$ ]] && (( TENSOR_PARALLEL_SIZE > 1 )); then
  DISTRIBUTED_EXECUTOR_BACKEND="${DISTRIBUTED_EXECUTOR_BACKEND:-mp}"
  VLLM_WORKER_MULTIPROC_METHOD="${VLLM_WORKER_MULTIPROC_METHOD:-spawn}"
  VLLM_DISABLE_CUSTOM_ALL_REDUCE="${VLLM_DISABLE_CUSTOM_ALL_REDUCE:-true}"
  MAX_PARALLEL_LOADING_WORKERS="${MAX_PARALLEL_LOADING_WORKERS:-1}"
  DISTRIBUTED_TIMEOUT_SECONDS="${DISTRIBUTED_TIMEOUT_SECONDS:-120}"
  NCCL_DEBUG="${NCCL_DEBUG:-WARN}"
  NCCL_ASYNC_ERROR_HANDLING="${NCCL_ASYNC_ERROR_HANDLING:-1}"

  VLLM_ENV_ARGV+=(
    VLLM_WORKER_MULTIPROC_METHOD=$VLLM_WORKER_MULTIPROC_METHOD
    NCCL_DEBUG=$NCCL_DEBUG
    NCCL_ASYNC_ERROR_HANDLING=$NCCL_ASYNC_ERROR_HANDLING
  )
  VLLM_HANG_FIX_ARGV+=(
    --distributed-executor-backend "$DISTRIBUTED_EXECUTOR_BACKEND"
    --max-parallel-loading-workers "$MAX_PARALLEL_LOADING_WORKERS"
    --distributed-timeout-seconds "$DISTRIBUTED_TIMEOUT_SECONDS"
  )

  if [ "$VLLM_DISABLE_CUSTOM_ALL_REDUCE" != "false" ]; then
    VLLM_HANG_FIX_ARGV+=(--disable-custom-all-reduce)
  fi
fi

start() {
  echo "Starting LLM Engine"
  echo "Model: $MODEL_NAME"
  echo "GPU: $GPU"
  echo "Tensor parallel size: $TENSOR_PARALLEL_SIZE"
  echo "Port: $PORT"
  echo "NCCL_P2P_DISABLE: $NCCL_P2P_DISABLE"
  echo "VLLM_USE_FLASHINFER_SAMPLER: $VLLM_USE_FLASHINFER_SAMPLER"

  if [ ! -d "$MODEL_NAME" ]; then
    echo "Model not found at: $MODEL_NAME"
    echo "Available models in $MODEL_BASE:"
    ls -la "$MODEL_BASE"/ 2>/dev/null || echo "Base path not found"
    exit 1
  fi

  if [ -f "$PID_FILE" ] && ps -p "$(cat "$PID_FILE")" > /dev/null 2>&1; then
    echo "Already running. PID: $(cat "$PID_FILE")"
    exit 0
  fi

  if lsof -i :"$PORT" > /dev/null 2>&1; then
    echo "Port $PORT is already in use."
    lsof -i :"$PORT"
    exit 1
  fi

  echo "Starting server..."

  setsid env "${VLLM_ENV_ARGV[@]}" \
    "$VLLM_BIN" serve "$MODEL_NAME" \
      --host 0.0.0.0 \
      --port $PORT \
      --gpu-memory-utilization $GPU_MEMORY_UTILIZATION \
      --max-model-len $MAX_MODEL_LEN \
      --trust-remote-code \
      --tensor-parallel-size "$TENSOR_PARALLEL_SIZE" \
      "${VLLM_HANG_FIX_ARGV[@]}" \
      --enable-prefix-caching \
      --served-model-name $SERVED_MODEL_NAME \
      "${VLLM_EXTRA_ARGV[@]}" \
      > "$LOG_FILE" 2>&1 &

  echo $! > "$PID_FILE"

  sleep 5

  if ps -p "$(cat "$PID_FILE")" > /dev/null 2>&1; then
    echo "Started. PID: $(cat "$PID_FILE")"
    echo "Logs: tail -f $LOG_FILE"
  else
    echo "Failed to start. Check logs:"
    tail -n 80 "$LOG_FILE"
    rm -f "$PID_FILE"
    exit 1
  fi
}

stop() {
  echo "Stopping LLM Engine"

  if [ ! -f "$PID_FILE" ]; then
    echo "PID file not found."
    return 0
  fi

  PID=$(cat "$PID_FILE")

  if ! ps -p "$PID" > /dev/null 2>&1; then
    echo "Process not running. Removing PID file."
    rm -f "$PID_FILE"
    return 0
  fi

  echo "Stopping PID: $PID"

  kill -TERM -- "-$PID" 2>/dev/null || kill -TERM "$PID"

  sleep 10

  if ps -p "$PID" > /dev/null 2>&1; then
    echo "Process still alive. Force killing..."
    kill -KILL -- "-$PID" 2>/dev/null || kill -KILL "$PID"
  fi

  rm -f "$PID_FILE"
  echo "Stopped."
}

status() {
  if [ -f "$PID_FILE" ] && ps -p "$(cat "$PID_FILE")" > /dev/null 2>&1; then
    echo "LLM Engine is running. PID: $(cat "$PID_FILE")"
  else
    echo "LLM Engine is stopped."
  fi

  echo ""
  echo "Port:"
  lsof -i :"$PORT" 2>/dev/null || true
}

case "$1" in
  start)
    start
    ;;
  stop)
    stop
    ;;
  restart)
    stop
    sleep 3
    start
    ;;
  status)
    status
    ;;
  logs)
    tail -f "$LOG_FILE"
    ;;
  *)
    echo "Usage: $0 {start|stop|restart|status|logs}"
    echo "Model path: $MODEL_NAME"
    echo "Port: $PORT"
    ;;
esac
