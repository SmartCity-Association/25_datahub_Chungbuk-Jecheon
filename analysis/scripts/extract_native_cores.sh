#!/usr/bin/env bash
set -euo pipefail
umask 077

image=${1:?Usage: bash scripts/extract_native_cores.sh LOCAL_IMAGE OUTPUT_DIR}
out=${2:?Pass a new output directory outside version control}
abi=cpython-313-x86_64-linux-gnu

if [[ $(docker image inspect --format '{{.Os}}/{{.Architecture}}' "$image") != linux/amd64 ]]; then
  printf 'An approved local Linux/amd64 image is required.\n' >&2
  exit 1
fi
mkdir -m 700 -- "$out"
mkdir -m 700 -- "$out/cores"
id=$(docker create --pull=never --network none "$image")
trap 'docker rm "$id" >/dev/null' EXIT
docker cp "$id:/app/module/cores/." "$out/cores/"
docker cp "$id:/app/module/private_etl.$abi.so" "$out/"
shopt -s nullglob
files=("$out"/cores/*."$abi".so)
if (( ${#files[@]} == 0 )); then
  printf 'No CPython 3.13 amd64 analysis cores found.\n' >&2
  exit 1
fi
printf 'Extracted %d cores plus private_etl; keep this directory out of Git.\n' "${#files[@]}"
