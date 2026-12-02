#!/usr/bin/env bash
# Compatibility entry point; keep behavior in scripts/build-and-run.sh.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec bash "$ROOT_DIR/scripts/build-and-run.sh" "$@"
