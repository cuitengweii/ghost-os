# Telegram Bot Bridge

This is a minimal Telegram bot entrypoint for Ghost OS workspace use.

## What it does

- Polls Telegram Bot API for text messages
- Replies through `Codex CLI` by default
- Can optionally reply through OpenAI Responses API
- Can fall back to echo mode
- Keeps lightweight chat continuity with `previous_response_id`

## Required environment variables

```bash
export TELEGRAM_BOT_TOKEN="your-bot-token"
```

## Optional environment variables

```bash
export TELEGRAM_REPLY_MODE="codex"   # codex | openai | echo
export CODEX_BIN="/Applications/Codex.app/Contents/Resources/codex"
export CODEX_CWD="/Users/cuitengwei/Allen/GitHub/ghost-os"
export OPENAI_API_KEY="your-openai-api-key"
export OPENAI_MODEL="gpt-4.1-mini"
export TELEGRAM_SYSTEM_PROMPT="You are a concise, practical assistant replying inside Telegram."
export TELEGRAM_POLL_TIMEOUT="30"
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
- `codex` mode uses `codex exec` non-interactively, so each incoming message is handled as a fresh request.
