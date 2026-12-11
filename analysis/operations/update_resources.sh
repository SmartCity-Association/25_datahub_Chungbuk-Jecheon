#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/container_config.sh"

running=$(sudo docker inspect "$NAME" --format '{{.State.Running}}')
if [[ "$running" != false ]]; then
  printf 'Wait for analysis to finish, then stop %s before changing memory.\n' "$NAME" >&2
  exit 1
fi
image=$(sudo docker inspect "$NAME" --format '{{.Config.Image}}')
if [[ "$image" != "$IMAGE" ]]; then
  printf 'Configured image does not match the existing container.\n' >&2
  exit 1
fi
check_resources
sudo docker update --memory "${CONTAINER_MEMORY_MB}m" --memory-swap "${CONTAINER_MEMORY_MB}m" "$NAME"
sudo docker inspect "$NAME" --format 'Memory={{.HostConfig.Memory}} MemorySwap={{.HostConfig.MemorySwap}}'
printf 'Limits updated. Start with: sudo docker start %s\n' "$NAME"
