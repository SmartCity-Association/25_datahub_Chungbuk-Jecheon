#!/bin/bash

# SGuard JailbreakFilter (input guard) — SamsungSDS-Research/
# SGuard-JailbreakFilter-2B-v1, served via vLLM as an OpenAI-compatible
# chat endpoint. The rag-worker input_guard node calls /v1/chat/completions
# with max_tokens=1 + logprobs and reads the safe/unsafe label token.
#
# The production host runs this guard on GPU 2, separately from the LLM.
# SGUARD_GPU takes precedence over the legacy single-engine GPU override.

ENGINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL_ROOT="${MODEL_ROOT:-$ENGINE_DIR/../models}"
MODEL_BASE="${MODEL_BASE:-$MODEL_ROOT/guard}"
MODEL_NAME="${MODEL_NAME:-$MODEL_BASE/SGuard-JailbreakFilter-2B-v1}"
PORT="${PORT:-8150}"
LOG_FILE="/tmp/vllm-jailbreak.log"
PID_FILE="/tmp/vllm-jailbreak.pid"
GPU="${GPU:-2}"
GPU="${SGUARD_GPU:-$GPU}"
VLLM_BIN="${VLLM_BIN:-vllm}"

GPU_MEMORY_UTILIZATION="${GPU_MEMORY_UTILIZATION:-0.8}"
GPU_MEMORY_UTILIZATION="${SGUARD_GPU_MEMORY_UTILIZATION:-$GPU_MEMORY_UTILIZATION}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-4096}"
MAX_MODEL_LEN="${SGUARD_MAX_MODEL_LEN:-$MAX_MODEL_LEN}"

start() {
  echo "Starting Jailbreak (SGuard) Engine"
  echo "Model: $MODEL_NAME"
  echo "GPU: $GPU"
  echo "Port: $PORT"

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

  setsid env \
    CUDA_DEVICE_ORDER=PCI_BUS_ID \
    CUDA_VISIBLE_DEVICES=$GPU \
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    "$VLLM_BIN" serve "$MODEL_NAME" \
      --host 0.0.0.0 \
      --port $PORT \
      --gpu-memory-utilization $GPU_MEMORY_UTILIZATION \
      --max-model-len $MAX_MODEL_LEN \
      --trust-remote-code \
      --tensor-parallel-size 1 \
      --enable-prefix-caching \
      --served-model-name jailbreak-model \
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
  echo "Stopping Jailbreak (SGuard) Engine"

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
    echo "Jailbreak (SGuard) Engine is running. PID: $(cat "$PID_FILE")"
  else
    echo "Jailbreak (SGuard) Engine is stopped."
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
