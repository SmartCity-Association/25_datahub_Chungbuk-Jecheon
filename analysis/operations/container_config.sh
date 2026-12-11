#!/usr/bin/env bash
OPS=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$OPS/container.env"
HOST_RESERVED_MEMORY_MB=${HOST_RESERVED_MEMORY_MB:-0}
if [[ ! "$CONTAINER_MEMORY_MB" =~ ^(0|[1-9][0-9]*)$ ]] || (( CONTAINER_MEMORY_MB < 4096 )); then
  printf 'Invalid CONTAINER_MEMORY_MB; minimum is 4096 MiB.\n' >&2
  exit 1
fi
if [[ ! "$HOST_RESERVED_MEMORY_MB" =~ ^(0|[1-9][0-9]*)$ ]]; then
  printf 'Invalid HOST_RESERVED_MEMORY_MB. Use a nonnegative MiB value.\n' >&2
  exit 1
fi

check_resources() {
  local host_total
  host_total=$(awk '$1 == "MemTotal:" { print int($2 / 1024); exit }' /proc/meminfo)
  if [[ -z "$host_total" ]] || (( CONTAINER_MEMORY_MB + HOST_RESERVED_MEMORY_MB > host_total )); then
    printf 'Host total %s MiB cannot fit %s MiB for analysis plus %s MiB reserved.\n' \
      "$host_total" "$CONTAINER_MEMORY_MB" "$HOST_RESERVED_MEMORY_MB" >&2
    exit 1
  fi
  sudo docker image inspect "$IMAGE" >/dev/null
  sudo docker run --rm --pull=never --network none --memory 256m --memory-swap 256m \
    --mount "type=bind,source=$OPS,target=/ops,readonly" \
    --env PYTHONPATH=/app --env ANALYSIS_RESOURCE_CONFIG=/ops/runtime_resources.json \
    --entrypoint /opt/analysis-venv/bin/python "$IMAGE" -B /ops/check_resources.py "$CONTAINER_MEMORY_MB"
}
