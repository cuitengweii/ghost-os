#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
GHOST_BIN="$ROOT_DIR/.build/swiftpm/arm64-apple-macosx/debug/ghost"

if [[ ! -x "$GHOST_BIN" ]]; then
  echo "ghost binary not found: $GHOST_BIN" >&2
  echo "Run: swift build" >&2
  exit 1
fi

cat <<EOF
ghost mcp 不能像普通后台服务一样单独启动。

原因：
- 它是 stdio 模式的 MCP 服务
- 必须由 Codex / MCP 客户端拉起并保持 stdin 打开
- 脱离 Codex 单独 nohup 启动时，会立刻因 stdin closed 退出

正确用法：
1. 先启动 Codex
   bash scripts/start-codex.sh
2. 再在 Codex 里触发一次 ghost 工具调用
   例如让我执行一次 ghost_context / ghost_learn_status
3. 然后用下面命令检查 ghost mcp 是否已被 Codex 拉起
   bash scripts/check-ghost.sh

如果你只是想确认 ghost 二进制可用，可执行：
  $GHOST_BIN version
  $GHOST_BIN status
EOF
