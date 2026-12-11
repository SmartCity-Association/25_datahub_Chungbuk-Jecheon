#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
command="${1:-status}"
if [[ $# -gt 0 ]]; then shift; fi
if [[ "$command" == -h || "$command" == --help ]]; then
  echo "Usage: $0 {start|stop|status|logs|run} [--env-file PATH] [agent options]"
  exit 0
fi
env_file="${MLFLOW_DEPLOYMENT_ENV_FILE:-etc/smartcity/mlflow/.env.dev}"
args=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-file) env_file="${2:?Missing env file}"; shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
cd "$REPO_ROOT"
if [[ ! -f "$env_file" ]]; then echo "Env file not found: $env_file" >&2; exit 1; fi
set -a
source "$env_file"
set +a
python_bin="${PYTHON_BIN:-python3}"
runtime_dir="${MODELOPS_RUNTIME_DIR:-$REPO_ROOT/infra/modelops}"
export MODEL_STATUS_PATH="${MODEL_STATUS_PATH:-$runtime_dir/model-status.json}"
pid_file="$runtime_dir/deployment-agent.pid"
log_file="$runtime_dir/deployment-agent.log"
agent="$REPO_ROOT/scripts/modelops/model_deployment_agent.py"
agent_command=("$python_bin" "$agent")
if [[ ${#args[@]} -gt 0 ]]; then agent_command+=("${args[@]}"); fi

running() {
  [[ -f "$pid_file" ]] || return 1
  pid="$(cat "$pid_file")"
  [[ "$pid" =~ ^[0-9]+$ ]] || return 1
  local process_args
  process_args="$(ps -p "$pid" -o args= 2>/dev/null)" || return 1
  [[ "$process_args" == *"$agent"* ]]
}

case "$command" in
  start)
    if running; then echo "Deployment agent already running (PID $pid)"; exit 0; fi
    mkdir -p "$runtime_dir"
    umask 077
    nohup "${agent_command[@]}" >> "$log_file" 2>&1 &
    echo "$!" > "$pid_file"
    sleep 1
    if ! running; then tail -n 30 "$log_file" >&2; exit 1; fi
    echo "Deployment agent started (PID $pid). Logs: $log_file"
    ;;
  stop)
    if running; then
      kill -TERM "$pid"
      echo "Stop requested. An in-progress deployment will finish before the agent exits."
    else echo "Deployment agent is not running"; fi
    ;;
  status)
    if running; then echo "Deployment agent running (PID $pid)";
    else echo "Deployment agent is not running"; exit 1; fi
    ;;
  logs) tail -n 100 -f "$log_file" ;;
  run) exec "${agent_command[@]}" ;;
  *) echo "Usage: $0 {start|stop|status|logs|run} [--env-file PATH] [agent options]" >&2; exit 2 ;;
esac
