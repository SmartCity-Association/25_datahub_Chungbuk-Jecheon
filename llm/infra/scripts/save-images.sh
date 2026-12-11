#!/usr/bin/env bash
# Connected build host: prepare all WAS images.
set -euo pipefail
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${PYTHON_BIN:-python3}" "$script_dir/offline_bundle.py" build "$@"
