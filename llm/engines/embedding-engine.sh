#!/bin/bash

ENGINE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL_ROOT="${MODEL_ROOT:-$ENGINE_DIR/../models}"
MODEL_BASE="${MODEL_BASE:-$MODEL_ROOT/embedding}"
MODEL_NAME="${MODEL_NAME:-$MODEL_BASE/KURE-v1}"
PORT="${PORT:-8130}"
LOG_FILE="/tmp/vllm-embedding.log"
PID_FILE="/tmp/vllm-embedding.pid"
GPU="${GPU:-3}"
GPU="${EMBEDDING_GPU:-$GPU}"
VLLM_BIN="${VLLM_BIN:-vllm}"
GPU_MEMORY_UTILIZATION="${GPU_MEMORY_UTILIZATION:-0.3}"
GPU_MEMORY_UTILIZATION="${EMBEDDING_GPU_MEMORY_UTILIZATION:-$GPU_MEMORY_UTILIZATION}"
MAX_MODEL_LEN="${EMBEDDING_MAX_MODEL_LEN:-8192}"

start() {
  echo "Starting Embedding Engine"
  echo "Model: $MODEL_NAME"
  echo "GPU: $GPU"
  echo "Port: $PORT"

  if [ ! -d "$MODEL_NAME" ]; then
    echo "Model not found at: $MODEL_NAME"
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

  setsid env CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$GPU "$VLLM_BIN" serve "$MODEL_NAME" \
    --host 0.0.0.0 \
    --port $PORT \
    --runner pooling \
    --gpu-memory-utilization $GPU_MEMORY_UTILIZATION \
    --max-model-len $MAX_MODEL_LEN \
    --trust-remote-code \
    --tensor-parallel-size 1 \
    --max-num-seqs 32 \
    --max-num-batched-tokens 8192 \
    --served-model-name embedding-model \
    > "$LOG_FILE" 2>&1 &

  echo $! > "$PID_FILE"

  sleep 3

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
  echo "Stopping Embedding Engine"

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

  sleep 5

  if ps -p "$PID" > /dev/null 2>&1; then
    echo "Process still alive. Force killing..."
    kill -KILL -- "-$PID" 2>/dev/null || kill -KILL "$PID"
  fi

  rm -f "$PID_FILE"
  echo "Stopped."
}

status() {
  if [ -f "$PID_FILE" ] && ps -p "$(cat "$PID_FILE")" > /dev/null 2>&1; then
    echo "Embedding Engine is running. PID: $(cat "$PID_FILE")"
  else
    echo "Embedding Engine is stopped."
  fi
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
    sleep 2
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
