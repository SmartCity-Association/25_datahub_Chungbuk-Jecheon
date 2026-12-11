#!/usr/bin/env bash
# Offline WAS: verify and load only; never start, build or pull.
set -euo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON_BIN:-python3}" "$script_dir/offline_bundle.py" load "$@"
