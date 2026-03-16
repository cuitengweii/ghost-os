# Telegram Bot Bridge

This is a minimal Telegram bot entrypoint for Ghost OS workspace use.

## What it does

- Polls Telegram Bot API for text messages
- Replies through `Codex CLI` by default
- Can optionally relay into the currently open `Codex.app` desktop thread
- Can optionally reply through OpenAI Responses API
- Can fall back to echo mode
- Keeps lightweight chat continuity with `previous_response_id`
- Splits long replies into multiple Telegram messages while preserving paragraph and code-block boundaries where possible

## Required environment variables

```bash
export TELEGRAM_BOT_TOKEN="your-bot-token"
```

## Optional environment variables

```bash
export TELEGRAM_REPLY_MODE="codex"   # codex | codex_ui | openai | echo
export CODEX_BIN="/Applications/Codex.app/Contents/Resources/codex"
export CODEX_CWD="/Users/cuitengwei/Allen/GitHub/ghost-os"
export GHOST_CLI_BIN="/Users/cuitengwei/Allen/GitHub/ghost-os/.build/debug/ghost"
export OPENAI_API_KEY="your-openai-api-key"
export OPENAI_MODEL="gpt-4.1-mini"
export TELEGRAM_SYSTEM_PROMPT="You are a concise, practical assistant replying inside Telegram."
export TELEGRAM_POLL_TIMEOUT="30"
export TELEGRAM_CODEX_UI_TIMEOUT="240"
export TELEGRAM_CODEX_UI_SEND_MODE="return"  # return | cmd-return
export TELEGRAM_CODEX_UI_APP="Codex"
export TELEGRAM_CODEX_UI_THREAD_TITLE="Telegram 专属线程"
export TELEGRAM_PARSE_MODE="HTML"  # HTML | plain
export TELEGRAM_VISUAL_REPLY_MODE="auto"  # auto | always | off
```

## Run

```bash
cd /Users/cuitengwei/Allen/GitHub/ghost-os
python3 scripts/telegram_bot.py
```

## Telegram commands

- `/start` - show bot status
- `/mode` - show current reply mode
- `/reset` - clear stored conversation state for the current chat

## Notes

- Do not commit your bot token into source control.
- If the token was exposed in chat or logs, rotate it in `@BotFather`.
- This bridge currently supports text only.
- Long replies are auto-split to fit Telegram's message length limit.
- Default `TELEGRAM_PARSE_MODE="HTML"` uses Telegram's native rich-text tags for headings, quotes, and reconstructed code/table blocks.
- If Telegram rejects a formatted chunk, the bot automatically falls back to plain text for that chunk.
- `TELEGRAM_VISUAL_REPLY_MODE="auto"` sends a screenshot of the Codex dedicated thread for code/markdown-heavy replies; plain text replies still go through `sendMessage`.
- `codex` mode uses `codex exec` non-interactively, so each incoming message is handled as a fresh request.
- `codex_ui` mode is experimental. It relies on the currently open Codex desktop thread, Accessibility permission, and the composer keeping focus.
- `TELEGRAM_CODEX_UI_THREAD_TITLE` lets the relay switch into a dedicated Codex sidebar thread before each message, which is the recommended setup if you also keep chatting in another thread.
- Build the local CLI first if you want `codex_ui` to use the new `ghost codex-relay` command:

```bash
cd /Users/cuitengwei/Allen/GitHub/ghost-os
swift build
```
