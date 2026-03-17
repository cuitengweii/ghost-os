#!/usr/bin/env bash
set -euo pipefail

open -a Codex

echo "Codex launch requested."
echo "Check with:"
echo "  pgrep -fl 'Codex.app/Contents/MacOS/Codex|codex app-server'"
