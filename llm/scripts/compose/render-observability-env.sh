#!/usr/bin/env bash

set -euo pipefail

usage() {
  cat <<USAGE
Usage: $(basename "$0") --base PATH --chungbuk-env PATH --jecheon-env PATH --output PATH [--data-root PATH]

Creates the ignored observability runtime env without printing credentials.
Redis passwords are copied from the tenant env files.
USAGE
}

BASE=""
CHUNGBUK_ENV=""
JECHEON_ENV=""
OUTPUT=""
DATA_ROOT="/data2/smartcity/observability"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --base) BASE="${2:-}"; shift 2 ;;
    --chungbuk-env) CHUNGBUK_ENV="${2:-}"; shift 2 ;;
    --jecheon-env) JECHEON_ENV="${2:-}"; shift 2 ;;
    --output) OUTPUT="${2:-}"; shift 2 ;;
    --data-root) DATA_ROOT="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

for required in BASE CHUNGBUK_ENV JECHEON_ENV OUTPUT DATA_ROOT; do
  if [[ -z "${!required}" ]]; then
    echo "Missing required value: $required" >&2
    usage >&2
    exit 2
  fi
done

for input in "$BASE" "$CHUNGBUK_ENV" "$JECHEON_ENV"; do
  if [[ ! -f "$input" ]]; then
    echo "Input env file not found: $input" >&2
    exit 1
  fi
done

read_env_value() {
  local file="$1"
  local key="$2"
  local value
  value="$(awk -v key="$key" 'index($0, key "=") == 1 { print substr($0, length(key) + 2); exit }' "$file")"
  if [[ -z "$value" || "$value" == "changeme" ]]; then
    echo "Missing or placeholder $key in $file" >&2
    exit 1
  fi
  printf '%s' "$value"
}

upsert_env_key() {
  local file="$1"
  local key="$2"
  local value="$3"
  local temp_file
  temp_file="$(mktemp)"

  awk -v key="$key" -v value="$value" '
    BEGIN { updated = 0 }
    index($0, key "=") == 1 {
      print key "=" value
      updated = 1
      next
    }
    { print }
    END { if (!updated) print key "=" value }
  ' "$file" > "$temp_file"
  install -m 600 "$temp_file" "$file"
  rm -f "$temp_file"
}

chungbuk_password="$(read_env_value "$CHUNGBUK_ENV" REDIS_PASSWORD)"
jecheon_password="$(read_env_value "$JECHEON_ENV" REDIS_PASSWORD)"

mkdir -p "$(dirname "$OUTPUT")"
umask 077
if [[ "$BASE" != "$OUTPUT" ]]; then
  install -m 600 "$BASE" "$OUTPUT"
else
  chmod 600 "$OUTPUT"
fi
upsert_env_key "$OUTPUT" O11Y_DATA_ROOT "$DATA_ROOT"
upsert_env_key "$OUTPUT" CHUNGBUK_REDIS_PASSWORD "$chungbuk_password"
upsert_env_key "$OUTPUT" JECHEON_REDIS_PASSWORD "$jecheon_password"

echo "Rendered observability env: $OUTPUT (Redis passwords redacted)"
