# GHOST_OS Architecture

## Learning Architecture

### 1. MCP-hosted learning path
- Entry:
  `ghost_learn_start`, `ghost_learn_status`, `ghost_learn_stop`
- Implementation:
  `Sources/GhostOS/Learning/`
- Role:
  Supports learning inside the Codex MCP environment.
- Limitation:
  Event delivery may fail depending on how Codex hosts the child process and how macOS applies Input Monitoring to that process tree.

### 2. Terminal-hosted learning path
- Entry:
  `ghost learn`
  `scripts/learn.sh`
- Implementation:
  `Sources/ghost/LearnCommand.swift`
- Role:
  Stable manual workflow recording path executed from a user-authorized Terminal process.
- Output:
  Raw learning result persisted automatically to `.tmp/learn/<app>/<task>/<timestamp>.json` unless an explicit output path is provided.

## Recording Flow
1. User starts learning from Terminal.
2. Optional delay allows the user to switch to the target app.
3. Recorder starts CGEvent tap and watches mouse / keyboard / scroll activity.
4. Recording auto-stops after 5 seconds of mouse inactivity.
5. Result is serialized to a file under `.tmp/learn/<app>/<task>/<timestamp>.json`.

## Sample Lifecycle
- `raw`
  Freshly captured learning sample, not yet promoted.
- future `promoted`
  Sample validated and ready to be turned into a recipe / structured action.

## Current Promotion Boundary
- Recording and persistence are now handled in the Terminal-hosted path.
- Recipe synthesis is still a separate step.
- The next promotion target is a stable `codex/switch-thread` abstraction derived from repeated raw samples.

## Startup Model
- `Codex` startup and `ghost mcp` startup are logically separate concerns.
- `Codex` launches as the desktop application.
- `ghost mcp` exists only as a stdio MCP child process owned by Codex.
- Terminal learning does not depend on `ghost mcp` being manually launched.
