#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/container_config.sh"

if sudo docker container inspect "$NAME" >/dev/null 2>&1; then
  printf 'Already exists: %s. Use update_resources.sh for memory changes.\n' "$NAME" >&2
  exit 1
fi
check_resources
preprocessing=()
if [[ -d "$OPS/preprocessing_patch" ]]; then
  for path in preprocessing/etl/enrichment.py preprocessing/etl/runner.py preprocessing/src/cb/juso_address.py module/hub_sources.py; do
    file="$OPS/preprocessing_patch/$path"
    if [[ ! -r "$file" ]]; then
      printf 'Missing preprocessing override: %s\n' "$file" >&2
      exit 1
    fi
    preprocessing+=(--mount "type=bind,source=$file,target=/app/$path,readonly")
  done
fi
reference=()
if [[ -n "${REFERENCE_DIR:-}" ]]; then
  if [[ "$REFERENCE_DIR" != /* || ! -d "$REFERENCE_DIR" || "$REFERENCE_DIR" == *,* ]]; then
    printf 'REFERENCE_DIR must be an existing absolute path without commas.\n' >&2
    exit 1
  fi
  reference=(--mount "type=bind,source=$REFERENCE_DIR,target=/app/preprocessing/reference,readonly")
fi
sudo docker volume create "$VOLUME" >/dev/null
scratch=()
if [[ -n "${DUCKDB_SCRATCH_DIR:-}" ]]; then
  if [[ "$DUCKDB_SCRATCH_DIR" != /* || ! -d "$DUCKDB_SCRATCH_DIR" || "$DUCKDB_SCRATCH_DIR" == *,* ]]; then
    printf 'DUCKDB_SCRATCH_DIR must be an existing absolute path without commas.\n' >&2
    exit 1
  fi
  sudo docker run --rm --pull=never --network none --user 0:0 \
    --mount "type=volume,source=$VOLUME,target=/app/data" --entrypoint /bin/sh "$IMAGE" \
    -c 'install -d -o 10001 -g 10001 /app/data/work /app/data/work/private_partitions'
  scratch=(--mount "type=bind,source=$DUCKDB_SCRATCH_DIR,target=/app/data/work/private_partitions/work")
fi
sudo docker create --name "$NAME" --init --restart unless-stopped --stop-timeout 120 \
  --pull=never --network "$NETWORK" \
  --memory "${CONTAINER_MEMORY_MB}m" --memory-swap "${CONTAINER_MEMORY_MB}m" \
  --env PYTHONPATH=/app --env ANALYSIS_RESOURCE_CONFIG=/ops/runtime_resources.json \
  --mount "type=volume,source=$VOLUME,target=/app/data" \
  --mount "type=bind,source=$OPS,target=/ops,readonly" \
  "${preprocessing[@]}" \
  "${reference[@]}" \
  "${scratch[@]}" \
  --entrypoint /opt/analysis-venv/bin/python "$IMAGE" -B /ops/operate.py serve
sudo docker start "$NAME"
sudo docker inspect "$NAME" --format 'Memory={{.HostConfig.Memory}} MemorySwap={{.HostConfig.MemorySwap}}'
