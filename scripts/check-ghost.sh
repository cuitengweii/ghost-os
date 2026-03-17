#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
GHOST_BIN="$ROOT_DIR/.build/swiftpm/arm64-apple-macosx/debug/ghost"

echo "Codex:"
pgrep -fl 'Codex.app/Contents/MacOS/Codex' || true
echo
echo "app-server:"
pgrep -fl 'codex app-server' || true
echo
echo "ghost mcp:"
pgrep -fl "$GHOST_BIN mcp" || true
