#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
GHOST_BIN="$ROOT_DIR/.build/debug/ghost"

if [[ ! -x "$GHOST_BIN" ]]; then
  echo "ghost binary not found: $GHOST_BIN" >&2
  echo "Run: env DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer CLANG_MODULE_CACHE_PATH=.build/module-cache SWIFTPM_ENABLE_CLANG_MODULE_CACHE_OVERRIDE=1 swift build" >&2
  exit 1
fi

"$GHOST_BIN" learn "$@"
