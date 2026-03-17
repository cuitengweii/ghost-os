# GHOST_OS State

## Latest Milestone
- Added a Terminal-hosted learning path via `ghost learn`, separate from the Codex-hosted `ghost mcp` learning flow.
- Confirmed that workflow recording succeeds when started from Terminal with a startup delay, and that recorded actions can target `Codex` correctly.
- Split startup guidance conceptually into:
  - `Codex` application startup
  - `ghost mcp` lifecycle as a stdio child of Codex, not a standalone daemon

## What Was Resolved
- Clarified why `ghost mcp` cannot be launched as a normal background process:
  it exits immediately when stdin is closed.
- Confirmed the earlier learning failure was not the recorder itself, but the host process path:
  Codex-hosted learning could auto-stop but often failed to receive user input events.
- Added delayed learning start to let the user switch from Terminal into Codex before recording begins.
- Added a file-based convention for learning samples under `.tmp/learn/<app>/<task>/<timestamp>.json`.

## Current State
- `ghost learn` is now the preferred workflow-learning entrypoint for manual recording from Terminal.
- Raw learning samples should be treated as evidence, not immediately as recipes.
- Codex-hosted learning remains available but is not the reliable default for new training capture.

## Next Step
- Run another `codex/switch-thread` sample using the new file convention and validate that repeated runs stay consistent.
- Build the next layer that promotes a raw sample into a reusable recipe or action abstraction.
- Remove temporary learning debug logging after the new learning path is stable.
