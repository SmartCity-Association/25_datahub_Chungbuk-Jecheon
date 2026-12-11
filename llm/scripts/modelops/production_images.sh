#!/usr/bin/env bash
# Build on a connected machine; verify/load on production. Never starts services.
set -euo pipefail
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
command="${1:-}"
bundle="${2:-}"
usage() {
  echo "Usage: $0 build BUNDLE_DIR linux/amd64|linux/arm64 RELEASE"
  echo "       $0 load BUNDLE_DIR"
}
checksum() {
  if command -v sha256sum >/dev/null; then sha256sum "$@";
  else shasum -a 256 "$@"; fi
}
if [[ -z "$bundle" ]]; then usage; exit 2; fi
case "$command" in
  build)
    image_platform="${3:?Specify the production server platform}"
    release="${4:?Specify a unique release tag}"
    case "$image_platform" in linux/amd64|linux/arm64) ;; *) usage; exit 2 ;; esac
    if [[ ! "$release" =~ ^[a-zA-Z0-9_][a-zA-Z0-9_.-]*$ || "$release" == latest ]]; then
      echo "Use a concrete release tag, not latest" >&2; exit 2
    fi
    mkdir -p "$bundle"
    bundle="$(cd "$bundle" && pwd)"
    if [[ -e "$bundle/images.tar" ]]; then echo "Bundle already exists: $bundle" >&2; exit 2; fi
    mlflow_image="smartcity/mlflow:$release"
    postgres_image="smartcity/mlflow-postgres:$release"
    chat_image="smartcity/chat-api:$release"
    docker build --platform "$image_platform" -t "$mlflow_image" "$repo_root/infra/mlflow"
    docker build --platform "$image_platform" -t "$chat_image" -f "$repo_root/backend/chat-api/Dockerfile" "$repo_root/backend"
    docker pull --platform "$image_platform" postgres:16-alpine
    docker tag postgres:16-alpine "$postgres_image"
    printf 'MLFLOW_IMAGE=%s\nMLFLOW_POSTGRES_IMAGE=%s\nCHAT_API_IMAGE=%s\nIMAGE_PLATFORM=%s\n' \
      "$mlflow_image" "$postgres_image" "$chat_image" "$image_platform" > "$bundle/images.env"
    : > "$bundle/images.manifest"
    for img in "$mlflow_image" "$postgres_image" "$chat_image"; do
      printf '%s ' "$img" >> "$bundle/images.manifest"
      docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$img" >> "$bundle/images.manifest"
    done
    docker save -o "$bundle/images.tar" "$mlflow_image" "$postgres_image" "$chat_image"
    (cd "$bundle"; checksum images.tar images.env images.manifest > SHA256SUMS)
    echo "Bundle ready: $bundle"
    ;;
  load)
    bundle="$(cd "$bundle" && pwd)"
    (cd "$bundle"; checksum -c SHA256SUMS)
    image_platform=""
    while IFS='=' read -r key value; do
      if [[ "$key" == IMAGE_PLATFORM ]]; then image_platform="$value"; fi
    done < "$bundle/images.env"
    actual_platform="$(docker version --format '{{.Server.Os}}/{{.Server.Arch}}')"
    if [[ "$image_platform" != "$actual_platform" ]]; then
      echo "Bundle platform $image_platform differs from Docker server $actual_platform" >&2; exit 1
    fi
    docker load -i "$bundle/images.tar"
    while read -r img expected_id expected_platform; do
      actual="$(docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$img")"
      if [[ "$actual" != "$expected_id $expected_platform" || "$expected_platform" != "$image_platform" ]]; then
        echo "Imported image does not match manifest: $img" >&2; exit 1
      fi
    done < "$bundle/images.manifest"
    echo "Images verified. Apply images.env to the production configuration and use --no-build --pull never."
    ;;
  *) usage; exit 2 ;;
esac
