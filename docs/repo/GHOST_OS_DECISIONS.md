# GHOST_OS Decisions

## 2026-03-17 - Learning host should default to Terminal, not Codex child MCP

### Context
- Codex-hosted `ghost_learn_*` could start and auto-stop, but repeatedly failed to capture real input events from the user's workflow.
- Terminal-hosted execution successfully captured clicks in `Codex` after adding a startup delay.

### Decision
- Default future workflow-learning capture to the Terminal-hosted `ghost learn` command.
- Treat Codex-hosted learning as secondary / fallback, not the main training path.

### Why
- Input Monitoring and event-tap behavior is more predictable when the recording host is the user-authorized Terminal process.
- This avoids coupling recorder reliability to Codex startup, Codex networking, and Codex child-process permissions.

## 2026-03-17 - `ghost mcp` is stdio-only and must not be treated as a standalone daemon

### Context
- A helper script attempted to start `ghost mcp` via `nohup`, but it exited immediately with `stdin closed`.

### Decision
- Document and enforce that `ghost mcp` can only be launched by an MCP client such as Codex.
- Replace the misleading standalone launcher with guidance-only behavior.

### Why
- This matches the transport design of the MCP server and prevents false failure debugging.

## 2026-03-17 - Learning samples use structured file storage by app/task/timestamp

### Decision
- Store raw learning samples under:
  `.tmp/learn/<app>/<task>/<timestamp>.json`

### Metadata contract
- Required top-level fields:
  `app`, `task_description`, `created_at`, `action_count`, `auto_stopped`, `source`, `status`, `actions`
- Initial values:
  - `source = terminal-learn`
  - `status = raw`

### Why
- Prevents overwriting prior captures.
- Keeps cross-app tasks separated.
- Makes later promotion from raw samples to reusable recipes tractable.

## 2026-03-17 - Terminal learning should save results automatically instead of requiring chat pasteback

### Context
- Manual copy/paste of JSON learning results back into chat made each learning run unnecessarily expensive.
- Once Terminal-hosted learning was proven to capture real `Codex` clicks, the next bottleneck became result handoff.

### Decision
- `ghost learn` should save raw samples automatically to the structured learning directory by default.
- Chat follow-up should refer to the latest sample file, not require the user to paste the full JSON payload.

### Why
- Reduces operator friction.
- Keeps the raw sample intact.
- Makes repeat learning runs and later promotion into recipes easier to automate.
