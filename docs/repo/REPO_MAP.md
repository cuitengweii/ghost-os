# Ghost OS Repo Map

## Scope
- Repository: `ghost-os`
- Primary purpose: macOS accessibility automation via `ghost` CLI and Codex-integrated MCP tools.

## Key Areas
- `Sources/GhostOS/`
  Core library code for MCP dispatch, recipes, perception, actions, learning, and Codex relay.
- `Sources/ghost/`
  CLI entrypoint and commands such as `mcp`, `setup`, `doctor`, `status`, `version`, and `learn`.
- `scripts/`
  Local utility scripts for Codex startup, learning workflows, and process checks.
- `recipes/`
  Built-in automation recipes.
- `docs/`
  Repository knowledge base and progress tracking.

## Learning Workflow Routing
- MCP-hosted learning:
  `Sources/GhostOS/Learning/`
  Used by `ghost_learn_*` MCP tools when Codex can host the event tap correctly.
- Terminal-hosted learning:
  `Sources/ghost/LearnCommand.swift`
  `scripts/learn.sh`
  Preferred path for stable workflow recording when Codex child-process permissions are unreliable.

## Current Archive Documents
- `docs/repo/GHOST_OS_STATE.md`
- `docs/repo/GHOST_OS_DECISIONS.md`
- `docs/repo/GHOST_OS_ARCHITECTURE.md`
