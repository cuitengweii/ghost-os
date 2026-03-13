#!/usr/bin/env python3
"""
Minimal Telegram bot bridge.

Features:
- Long-poll Telegram Bot API
- Reply in echo mode by default
- If OPENAI_API_KEY is present, call OpenAI Responses API for replies
- Keep lightweight per-chat conversation continuity via previous_response_id

Required env:
- TELEGRAM_BOT_TOKEN

Optional env:
- OPENAI_API_KEY
- OPENAI_MODEL (default: gpt-4.1-mini)
- TELEGRAM_POLL_TIMEOUT (default: 30)
- TELEGRAM_SYSTEM_PROMPT
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


TELEGRAM_API_ROOT = "https://api.telegram.org"
OPENAI_API_ROOT = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-4.1-mini"
DEFAULT_PROMPT = (
    "You are a concise, practical assistant replying inside Telegram. "
    "Prefer short, useful answers."
)
DEFAULT_CODEX_CWD = "/Users/cuitengwei/Allen/GitHub/ghost-os"
DEFAULT_CODEX_BIN = "/Applications/Codex.app/Contents/Resources/codex"


class BotError(RuntimeError):
    pass


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    if value is not None:
        value = value.strip()
    return value or None


def post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise BotError(f"HTTP {exc.code} for {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise BotError(f"Request failed for {url}: {exc}") from exc


def get_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise BotError(f"HTTP {exc.code} for {url}: {body}") from exc
    except urllib.error.URLError as exc:
        raise BotError(f"Request failed for {url}: {exc}") from exc


class TelegramBot:
    def __init__(self) -> None:
        self.bot_token = env("TELEGRAM_BOT_TOKEN")
        if not self.bot_token:
            raise BotError("Missing TELEGRAM_BOT_TOKEN")

        self.openai_api_key = env("OPENAI_API_KEY")
        self.openai_model = env("OPENAI_MODEL", DEFAULT_MODEL) or DEFAULT_MODEL
        self.poll_timeout = int(env("TELEGRAM_POLL_TIMEOUT", "30") or "30")
        self.system_prompt = env("TELEGRAM_SYSTEM_PROMPT", DEFAULT_PROMPT) or DEFAULT_PROMPT
        self.reply_mode = env("TELEGRAM_REPLY_MODE", "codex") or "codex"
        self.codex_bin = env("CODEX_BIN", DEFAULT_CODEX_BIN) or DEFAULT_CODEX_BIN
        self.codex_cwd = env("CODEX_CWD", DEFAULT_CODEX_CWD) or DEFAULT_CODEX_CWD

        self.running = True
        self.offset = 0
        self.previous_response_ids: dict[int, str] = {}
        self.proxy_env = self._build_proxy_env()

    @property
    def telegram_base(self) -> str:
        return f"{TELEGRAM_API_ROOT}/bot{self.bot_token}"

    def api(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = post_json(f"{self.telegram_base}/{method}", payload)
        if not response.get("ok"):
            raise BotError(f"Telegram API {method} failed: {response}")
        return response

    def get_me(self) -> dict[str, Any]:
        response = get_json(f"{self.telegram_base}/getMe")
        if not response.get("ok"):
            raise BotError(f"Telegram getMe failed: {response}")
        return response["result"]

    def get_updates(self) -> list[dict[str, Any]]:
        payload = {
            "timeout": self.poll_timeout,
            "offset": self.offset,
            "allowed_updates": ["message"],
        }
        return self.api("getUpdates", payload)["result"]

    def send_message(self, chat_id: int, text: str, reply_to_message_id: int | None = None) -> None:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text[:4096],
        }
        if reply_to_message_id is not None:
            payload["reply_parameters"] = {"message_id": reply_to_message_id}
        self.api("sendMessage", payload)

    def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        self.api("sendChatAction", {"chat_id": chat_id, "action": action})

    def start_thinking_indicator(self, chat_id: int) -> tuple[threading.Event, threading.Thread]:
        stop_event = threading.Event()

        def worker() -> None:
            while not stop_event.is_set():
                try:
                    self.send_chat_action(chat_id, "typing")
                except Exception:
                    pass
                stop_event.wait(4.0)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return stop_event, thread

    def openai_reply(self, chat_id: int, user_text: str) -> str:
        if not self.openai_api_key:
            return f"Echo: {user_text}"

        payload: dict[str, Any] = {
            "model": self.openai_model,
            "instructions": self.system_prompt,
            "input": user_text,
        }

        previous_response_id = self.previous_response_ids.get(chat_id)
        if previous_response_id:
            payload["previous_response_id"] = previous_response_id

        response = post_json(
            OPENAI_API_ROOT,
            payload,
            headers={"Authorization": f"Bearer {self.openai_api_key}"},
        )

        response_id = response.get("id")
        if response_id:
            self.previous_response_ids[chat_id] = response_id

        output_text = response.get("output_text")
        if output_text:
            return output_text.strip()

        # Fallback parse for older / alternate payload shapes.
        for item in response.get("output", []):
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    text = content.get("text", "").strip()
                    if text:
                        return text

        raise BotError(f"OpenAI response missing text output: {response}")

    def codex_reply(self, user_text: str) -> str:
        if not os.path.isfile(self.codex_bin):
            raise BotError(f"Codex binary not found: {self.codex_bin}")

        prompt = (
            f"{self.system_prompt}\n\n"
            "Reply as a Telegram assistant. Keep it concise unless the user asks for more detail.\n\n"
            f"User message:\n{user_text}\n"
        )

        with tempfile.NamedTemporaryFile(prefix="codex-telegram-", suffix=".txt", delete=False) as output_file:
            output_path = output_file.name

        cmd = [
            self.codex_bin,
            "exec",
            "--skip-git-repo-check",
            "--dangerously-bypass-approvals-and-sandbox",
            "--output-last-message",
            output_path,
            "-C",
            self.codex_cwd,
            prompt,
        ]

        try:
            result = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=180,
                env={**os.environ, **self.proxy_env},
            )
        except subprocess.TimeoutExpired as exc:
            raise BotError(f"Codex timed out: {exc}") from exc

        if result.returncode != 0:
            stderr = (result.stderr or result.stdout or "").strip()
            raise BotError(f"Codex exec failed: {stderr}")

        try:
            with open(output_path, "r", encoding="utf-8") as fh:
                reply = fh.read().strip()
        finally:
            try:
                os.remove(output_path)
            except OSError:
                pass

        if not reply:
            raise BotError("Codex returned an empty reply")
        return reply

    def _build_proxy_env(self) -> dict[str, str]:
        proxy_env: dict[str, str] = {}
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            value = env(key)
            if value:
                proxy_env[key] = value

        if proxy_env:
            return proxy_env

        try:
            result = subprocess.run(
                ["scutil", "--proxy"],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except Exception:
            return proxy_env

        if result.returncode != 0 or not result.stdout:
            return proxy_env

        info: dict[str, str] = {}
        for raw_line in result.stdout.splitlines():
            line = raw_line.strip()
            if ":" not in line:
                continue
            key, value = [part.strip() for part in line.split(":", 1)]
            info[key] = value

        if info.get("HTTPEnable") == "1" and info.get("HTTPProxy") and info.get("HTTPPort"):
            proxy_env["HTTP_PROXY"] = f"http://{info['HTTPProxy']}:{info['HTTPPort']}"
            proxy_env["http_proxy"] = proxy_env["HTTP_PROXY"]
        if info.get("HTTPSEnable") == "1" and info.get("HTTPSProxy") and info.get("HTTPSPort"):
            proxy_env["HTTPS_PROXY"] = f"http://{info['HTTPSProxy']}:{info['HTTPSPort']}"
            proxy_env["https_proxy"] = proxy_env["HTTPS_PROXY"]
        if info.get("SOCKSEnable") == "1" and info.get("SOCKSProxy") and info.get("SOCKSPort"):
            proxy_env["ALL_PROXY"] = f"socks5://{info['SOCKSProxy']}:{info['SOCKSPort']}"
            proxy_env["all_proxy"] = proxy_env["ALL_PROXY"]

        return proxy_env

    def handle_message(self, message: dict[str, Any]) -> None:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        if chat_id is None:
            return

        text = (message.get("text") or "").strip()
        message_id = message.get("message_id")
        if not text:
            self.send_message(chat_id, "Only text messages are supported right now.", message_id)
            return

        if text == "/start":
            mode = self.reply_mode
            self.send_message(
                chat_id,
                f"Bot is online. Current reply mode: {mode}. Send me a text message.",
                message_id,
            )
            return

        if text == "/reset":
            self.previous_response_ids.pop(chat_id, None)
            self.send_message(chat_id, "Conversation context cleared.", message_id)
            return

        if text == "/mode":
            mode = self.reply_mode
            self.send_message(chat_id, f"Current reply mode: {mode}", message_id)
            return

        stop_event, indicator_thread = self.start_thinking_indicator(chat_id)
        try:
            if self.reply_mode == "codex":
                reply = self.codex_reply(text)
            elif self.reply_mode == "openai":
                reply = self.openai_reply(chat_id, text)
            else:
                reply = f"Echo: {text}"
        except Exception as exc:  # noqa: BLE001
            reply = f"Reply failed: {exc}"
        finally:
            stop_event.set()
            indicator_thread.join(timeout=0.2)

        self.send_message(chat_id, reply, message_id)

    def run(self) -> None:
        me = self.get_me()
        username = me.get("username", "<unknown>")
        print(f"Telegram bot connected: @{username}", flush=True)
        print("Reply mode: " + self.reply_mode, flush=True)
        if self.proxy_env:
            print("Proxy env: enabled", flush=True)

        while self.running:
            try:
                updates = self.get_updates()
            except Exception as exc:  # noqa: BLE001
                print(f"Polling error: {exc}", file=sys.stderr, flush=True)
                time.sleep(3)
                continue

            for update in updates:
                self.offset = max(self.offset, update["update_id"] + 1)
                message = update.get("message")
                if message:
                    self.handle_message(message)


def main() -> int:
    bot = TelegramBot()

    def stop(_: int, __: Any) -> None:
        bot.running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    try:
        bot.run()
    except BotError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
