# GHOST_OS State

## Latest Milestone
- Added a Terminal-hosted learning path via `ghost learn`, separate from the Codex-hosted `ghost mcp` learning flow.
- Confirmed that workflow recording succeeds when started from Terminal with a startup delay, and that recorded actions can target `Codex` correctly.
- Confirmed a real `Codex` thread-list click was captured successfully from the Terminal-hosted learning path.
- Added default structured sample persistence so learning runs no longer require manual JSON copy/paste back into chat.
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
- Verified that the `switch-thread` learning task can now capture a `Codex` click event instead of only terminal-side clicks.
- Removed the requirement to paste learning JSON manually by defaulting `ghost learn` output to the structured sample path.

## Current State
- `ghost learn` is now the preferred workflow-learning entrypoint for manual recording from Terminal.
- Raw learning samples should be treated as evidence, not immediately as recipes.
- Codex-hosted learning remains available but is not the reliable default for new training capture.
- The practical testing flow is now:
  run `bash scripts/learn.sh --task <task> --delay 5`, switch to the target app, complete the action, then let auto-stop persist a raw sample file.

## Next Step
- Run at least one more `codex/switch-thread` sample using the structured file path and compare the captured element metadata across runs.
- Build the next layer that promotes a raw sample into a reusable recipe or action abstraction, starting with `switch-thread`.
- Remove temporary learning debug logging after the new learning path is stable.
