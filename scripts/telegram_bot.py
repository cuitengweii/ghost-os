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
- TELEGRAM_REPLY_MODE (codex | codex_ui | openai | echo)
"""

from __future__ import annotations

import html
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


TELEGRAM_API_ROOT = "https://api.telegram.org"
OPENAI_API_ROOT = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-4.1-mini"
TELEGRAM_TEXT_LIMIT = 4096
DEFAULT_PROMPT = (
    "You are a concise, practical assistant replying inside Telegram. "
    "Prefer short, useful answers."
)
DEFAULT_CODEX_CWD = "/Users/cuitengwei/Allen/GitHub/ghost-os"
DEFAULT_CODEX_BIN = "/Applications/Codex.app/Contents/Resources/codex"
DEFAULT_GHOST_APP = "Codex"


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
        self.ghost_cli_bin = env("GHOST_CLI_BIN")
        self.codex_ui_timeout = int(env("TELEGRAM_CODEX_UI_TIMEOUT", "240") or "240")
        self.codex_ui_send_mode = env("TELEGRAM_CODEX_UI_SEND_MODE", "return") or "return"
        self.codex_ui_app = env("TELEGRAM_CODEX_UI_APP", DEFAULT_GHOST_APP) or DEFAULT_GHOST_APP
        self.codex_ui_thread_title = env("TELEGRAM_CODEX_UI_THREAD_TITLE")
        self.telegram_parse_mode = env("TELEGRAM_PARSE_MODE", "HTML")
        self.telegram_visual_mode = env("TELEGRAM_VISUAL_REPLY_MODE", "auto")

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
        formatted = self.format_for_telegram(text)
        chunks = self.split_telegram_text(formatted)
        for index, chunk in enumerate(chunks):
            payload: dict[str, Any] = {
                "chat_id": chat_id,
            }
            if reply_to_message_id is not None and index == 0:
                payload["reply_parameters"] = {"message_id": reply_to_message_id}

            rendered_text = chunk
            parse_mode = None
            if (self.telegram_parse_mode or "").upper() == "HTML":
                rendered_text = self.render_telegram_html(chunk)
                parse_mode = "HTML"

            payload["text"] = rendered_text
            if parse_mode:
                payload["parse_mode"] = parse_mode

            try:
                self.api("sendMessage", payload)
            except Exception:
                print(
                    f"Telegram rich send failed; falling back to plain text for chunk {index + 1}",
                    flush=True,
                )
                fallback_payload = dict(payload)
                fallback_payload.pop("parse_mode", None)
                fallback_payload["text"] = chunk
                self.api("sendMessage", fallback_payload)

    def send_photo(self, chat_id: int, photo_path: str, caption: str | None = None, reply_to_message_id: int | None = None) -> None:
        boundary = f"----CodexTelegramBoundary{uuid.uuid4().hex}"
        parts: list[bytes] = []

        def add_field(name: str, value: str) -> None:
            parts.append(f"--{boundary}\r\n".encode("utf-8"))
            parts.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
            parts.append(value.encode("utf-8"))
            parts.append(b"\r\n")

        add_field("chat_id", str(chat_id))
        if caption:
            add_field("caption", caption[:1024])
        if reply_to_message_id is not None:
            add_field("reply_parameters", json.dumps({"message_id": reply_to_message_id}, ensure_ascii=False))

        with open(photo_path, "rb") as fh:
            photo_bytes = fh.read()

        parts.append(f"--{boundary}\r\n".encode("utf-8"))
        parts.append(
            b'Content-Disposition: form-data; name="photo"; filename="codex-thread.png"\r\n'
        )
        parts.append(b"Content-Type: image/png\r\n\r\n")
        parts.append(photo_bytes)
        parts.append(b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))

        data = b"".join(parts)
        request = urllib.request.Request(
            f"{self.telegram_base}/sendPhoto",
            data=data,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise BotError(f"HTTP {exc.code} for sendPhoto: {body}") from exc
        except urllib.error.URLError as exc:
            raise BotError(f"sendPhoto failed: {exc}") from exc

        if not payload.get("ok"):
            raise BotError(f"Telegram sendPhoto failed: {payload}")

    def split_telegram_text(self, text: str) -> list[str]:
        normalized = text.replace("\r\n", "\n").strip()
        if not normalized:
            return [""]
        if len(normalized) <= TELEGRAM_TEXT_LIMIT:
            return [normalized]

        chunks: list[str] = []
        current = ""
        for block in self.iter_reply_blocks(normalized):
            if len(block) > TELEGRAM_TEXT_LIMIT:
                oversized_parts = self.split_oversized_block(block)
            else:
                oversized_parts = [block]

            for part in oversized_parts:
                separator = self.join_separator(current, part)
                candidate = f"{current}{separator}{part}" if current else part
                if len(candidate) <= TELEGRAM_TEXT_LIMIT:
                    current = candidate
                    continue
                if current:
                    chunks.append(current)
                current = part

        if current:
            chunks.append(current)

        return chunks or [normalized[:TELEGRAM_TEXT_LIMIT]]

    def iter_reply_blocks(self, text: str) -> list[str]:
        blocks: list[str] = []
        parts = text.split("```")
        for index, part in enumerate(parts):
            if index % 2 == 1:
                block = f"```{part}```".strip()
                if block:
                    blocks.append(block)
                continue
            for paragraph in part.split("\n\n"):
                cleaned = paragraph.strip()
                if cleaned:
                    blocks.append(cleaned)
        return blocks

    def split_oversized_block(self, block: str) -> list[str]:
        if len(block) <= TELEGRAM_TEXT_LIMIT:
            return [block]

        lines = block.splitlines()
        if len(lines) == 1:
            return self.split_plain_line(block)

        parts: list[str] = []
        current = ""
        for line in lines:
            candidate = line if not current else f"{current}\n{line}"
            if len(candidate) <= TELEGRAM_TEXT_LIMIT:
                current = candidate
                continue
            if current:
                parts.append(current)
            if len(line) <= TELEGRAM_TEXT_LIMIT:
                current = line
            else:
                line_parts = self.split_plain_line(line)
                parts.extend(line_parts[:-1])
                current = line_parts[-1]
        if current:
            parts.append(current)
        return parts

    def split_plain_line(self, text: str) -> list[str]:
        parts: list[str] = []
        remaining = text.strip()
        while len(remaining) > TELEGRAM_TEXT_LIMIT:
            split_at = remaining.rfind(" ", 0, TELEGRAM_TEXT_LIMIT)
            if split_at <= 0:
                split_at = TELEGRAM_TEXT_LIMIT
            parts.append(remaining[:split_at].rstrip())
            remaining = remaining[split_at:].lstrip()
        if remaining:
            parts.append(remaining)
        return parts

    def join_separator(self, current: str, next_block: str) -> str:
        if not current:
            return ""
        if current.endswith("```") or next_block.startswith("```"):
            return "\n\n"
        return "\n\n"

    def format_for_telegram(self, text: str) -> str:
        normalized = self.clean_reply_noise(text.replace("\r\n", "\n")).strip()
        if not normalized:
            return normalized

        lines = normalized.split("\n")
        output: list[str] = []
        index = 0
        table_block_count = 0
        pending_language = ""
        pending_code_prefix = ""

        while index < len(lines):
            line = lines[index]
            stripped = line.strip()

            if stripped.startswith("```"):
                language = stripped[3:].strip()
                code_lines: list[str] = []
                index += 1
                while index < len(lines) and not lines[index].strip().startswith("```"):
                    code_lines.append(lines[index].rstrip())
                    index += 1
                output.append(self.render_plain_code_block("\n".join(code_lines).rstrip(), language))
                if index < len(lines) and lines[index].strip().startswith("```"):
                    index += 1
                continue

            if self.looks_like_table_header(lines, index):
                table_block_count += 1
                table_lines = [lines[index].rstrip(), lines[index + 1].rstrip()]
                index += 2
                while index < len(lines) and "|" in lines[index]:
                    table_lines.append(lines[index].rstrip())
                    index += 1
                output.append(self.render_plain_code_block("\n".join(table_lines).rstrip(), ""))
                continue

            if stripped.startswith(">"):
                quote_lines: list[str] = []
                while index < len(lines) and lines[index].strip().startswith(">"):
                    quote_lines.append(lines[index].strip().lstrip(">").strip())
                    index += 1
                output.extend([f"> {quote}" if quote else ">" for quote in quote_lines])
                continue

            if self.is_horizontal_rule(stripped):
                output.append("────────")
                index += 1
                continue

            if stripped.startswith("#"):
                title = stripped.lstrip("#").strip()
                output.append(f"## {self.apply_inline_markers(title)}")
                index += 1
                continue

            standalone_language = self.extract_standalone_language(stripped)
            if standalone_language:
                next_line = lines[index + 1].strip() if index + 1 < len(lines) else ""
                if next_line and (
                    self.looks_like_code_start(next_line)
                    or self.looks_like_code_continuation(next_line)
                    or self.split_mixed_code_line(next_line)[1]
                ):
                    pending_language = standalone_language
                    index += 1
                    continue

            embedded_language, embedded_prefix = self.extract_language_prefix_fragment(stripped)
            if embedded_language:
                next_line = lines[index + 1].strip() if index + 1 < len(lines) else ""
                if self.looks_like_code_fragment_start(next_line):
                    pending_language = embedded_language
                    pending_code_prefix = embedded_prefix
                    index += 1
                    continue

            if re.fullmatch(r"[A-Za-z_]{1,8}", stripped):
                next_line = lines[index + 1].strip() if index + 1 < len(lines) else ""
                if self.looks_like_code_fragment_start(next_line):
                    pending_code_prefix = stripped
                    index += 1
                    continue

            plain_part, code_part, language = self.split_mixed_code_line(line)
            if pending_code_prefix:
                if code_part:
                    code_part = pending_code_prefix + code_part
                    pending_code_prefix = ""
                elif self.looks_like_code_start(stripped) or self.looks_like_code_fragment_start(stripped):
                    code_part = pending_code_prefix + stripped
                    plain_part = ""
                    language = pending_language or "text"
                    pending_code_prefix = ""
                else:
                    output.append(self.apply_inline_markers(pending_code_prefix))
                    pending_code_prefix = ""
            if not code_part and pending_language and self.looks_like_code_start(stripped):
                code_part = stripped
                language = pending_language
                plain_part = ""
            elif code_part and language == "text" and pending_language:
                language = pending_language
            if plain_part:
                output.append(self.apply_inline_markers(plain_part))
                pending_language = ""
            if code_part:
                code_lines = [code_part]
                pending_language = ""
                pending_code_prefix = ""
                trailing_plain = ""
                index += 1
                while index < len(lines):
                    continuation = lines[index].strip()
                    if not continuation:
                        next_line = lines[index + 1].strip() if index + 1 < len(lines) else ""
                        if next_line and self.looks_like_code_continuation(next_line):
                            code_lines.append("")
                            index += 1
                            continue
                        break
                    continuation_parts = self.split_code_continuation_line(continuation)
                    if not continuation_parts:
                        break
                    continuation_code, trailing_plain = continuation_parts
                    code_lines.append(continuation_code)
                    index += 1
                    if trailing_plain:
                        break
                output.append(
                    self.render_plain_code_block(
                        self.prettify_code_block("\n".join(code_lines)),
                        language if language != "text" else "",
                    )
                )
                if trailing_plain:
                    output.append(self.apply_inline_markers(trailing_plain))
                continue
            if not plain_part and not code_part:
                output.append("")
                pending_language = ""
                pending_code_prefix = ""
            index += 1

        formatted = "\n".join(output)
        formatted = re.sub(r"\n{3,}", "\n\n", formatted)
        return formatted.strip()

    def render_plain_code_block(self, body: str, language: str = "") -> str:
        content = body.rstrip() if body.strip() else "(空)"
        if language:
            return f"```{language}\n{content}\n```"
        return f"```\n{content}\n```"

    def looks_like_table_header(self, lines: list[str], index: int) -> bool:
        if index + 1 >= len(lines):
            return False
        header = lines[index].strip()
        separator = lines[index + 1].strip()
        return "|" in header and bool(re.fullmatch(r"[:\-\|\s]+", separator)) and "-" in separator

    def is_horizontal_rule(self, line: str) -> bool:
        return line in {"---", "***", "___"}

    def apply_inline_markers(self, text: str) -> str:
        transformed = text
        transformed = re.sub(r"`([^`\n]+)`", r"「\1」", transformed)
        transformed = re.sub(r"\*\*([^*\n]+)\*\*", r"【\1】", transformed)
        transformed = re.sub(r"__([^_\n]+)__", r"【\1】", transformed)
        transformed = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", transformed)
        return self.highlight_code_terms(transformed)

    def highlight_code_terms(self, text: str) -> str:
        protected = text

        import_phrase_pattern = re.compile(
            r"(?<![A-Za-z0-9_`「])"
            r"(from\s+[A-Za-z_][A-Za-z0-9_]*\s+import\s+\.\.\.|from\s+[A-Za-z_][A-Za-z0-9_]*\s+import\s+[A-Za-z0-9_*,\s]+)"
            r"(?![A-Za-z0-9_])"
        )
        protected = import_phrase_pattern.sub(r"「\1」", protected)

        filename_pattern = re.compile(
            r"(?<![A-Za-z0-9_`「])"
            r"([A-Za-z0-9_./-]+\.(?:py|ts|tsx|js|jsx|json|ya?ml|toml|md|sql|sh|bash|zsh|swift|java|kt|go|rs|c|cc|cpp|h|hpp|html|css|scss|vue|rb|php|env))"
            r"(?![A-Za-z0-9_])"
        )
        protected = filename_pattern.sub(r"「\1」", protected)

        path_pattern = re.compile(r"(?<!`)(/[A-Za-z0-9_./-]+)")
        protected = path_pattern.sub(r"「\1」", protected)

        code_terms = [
            "set", "dict", "list", "tuple", "enumerate", "range", "print", "lambda",
            "async", "await", "class", "def", "json", "yaml",
            "sql", "python", "typescript", "javascript", "html", "css", "bash", "shell",
        ]
        for term in code_terms:
            protected = re.sub(
                rf"(?<![A-Za-z0-9_`「])({re.escape(term)})(?![A-Za-z0-9_」])",
                r"「\1」",
                protected,
                flags=re.IGNORECASE,
            )

        return protected

    def split_mixed_code_line(self, text: str) -> tuple[str, str, str]:
        stripped = text.strip()
        if not stripped:
            return "", "", "text"

        if re.match(r"^from\s+[A-Za-z_][A-Za-z0-9_]*\s+import\s+\.\.\.$", stripped):
            return stripped, "", "text"

        if re.match(r"^(from\s+[A-Za-z_]|import\s+[A-Za-z_]|print\(|[A-Za-z_][A-Za-z0-9_]*\s*=)", stripped):
            cjk_chars = re.findall(r"[\u4e00-\u9fff]", stripped)
            if len(cjk_chars) >= 6 and any(token in stripped for token in ("这", "表示", "通常", "这样", "用于", "配置", "模块", "读取", "使用")):
                return stripped, "", "text"

        sentence_split = self.split_sentence_and_code(stripped)
        if sentence_split is not None:
            return sentence_split

        patterns = [
            ("python", r"(python)(def|class|for|while|if|from|import|print|@|[A-Za-z_]+\(|[A-Za-z_][A-Za-z0-9_]*\s*=)"),
            ("javascript", r"(javascript)(function|const|let|var|class|import|export|\(|[A-Za-z_]+\(|[A-Za-z_$][A-Za-z0-9_$]*\s*=)"),
            ("typescript", r"(typescript)(function|const|let|var|class|import|export|\(|[A-Za-z_]+\(|[A-Za-z_$][A-Za-z0-9_$]*\s*=)"),
            ("bash", r"(bash)(#!/|echo|if|for|while|export|cd|mkdir|python|pip|npm)"),
            ("shell", r"(shell)(#!/|echo|if|for|while|export|cd|mkdir|python|pip|npm)"),
            ("sql", r"(sql)(select|insert|update|delete|create|with)"),
            ("json", r"(json)(\\{|\\[|\"[A-Za-z0-9_-]+\")"),
            ("html", r"(html)(<[A-Za-z!/])"),
            ("css", r"(css)(\\.[A-Za-z_-]|#[A-Za-z_-]|[A-Za-z_-]+\\s*\\{)"),
        ]

        lower = stripped.lower()
        for language, pattern in patterns:
            match = re.search(pattern, lower)
            if not match:
                continue
            split_at = match.start(1)
            plain = stripped[:split_at].strip()
            code = stripped[match.end(1):].strip()
            if self.looks_like_code_start(code):
                return plain, code, language

        if self.looks_like_code(stripped):
            return "", stripped, "text"

        if self.looks_like_code_start(stripped):
            return "", stripped, "text"

        return stripped, "", "text"

    def extract_standalone_language(self, text: str) -> str:
        stripped = text.strip().lower()
        if stripped in {"python", "javascript", "typescript", "bash", "shell", "sql", "json", "html", "css"}:
            return stripped
        return ""

    def extract_language_prefix_fragment(self, text: str) -> tuple[str, str]:
        stripped = text.strip()
        lowered = stripped.lower()
        for language in ("python", "javascript", "typescript", "bash", "shell", "sql", "json", "html", "css"):
            if lowered.startswith(language) and len(stripped) > len(language):
                suffix = stripped[len(language):].strip()
                if re.fullmatch(r"[A-Za-z_]{1,8}", suffix):
                    return language, suffix
        return "", ""

    def looks_like_code_fragment_start(self, text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        patterns = [
            r"^[A-Za-z_][A-Za-z0-9_]*\s*=",
            r"^[A-Za-z_][A-Za-z0-9_]*\(",
            r"^[A-Za-z_][A-Za-z0-9_]*\)$",
            r"^\(",
            r"^\d+\):$",
            r"^(for|if|while|print|from|import)\b",
        ]
        return any(re.match(pattern, stripped) for pattern in patterns)

    def split_code_continuation_line(self, text: str) -> tuple[str, str] | None:
        stripped = text.strip()
        if not stripped:
            return None

        leading_fragment = self.extract_leading_code_fragment(stripped)
        if leading_fragment is not None:
            return leading_fragment

        if self.looks_like_code_continuation(stripped):
            return stripped, ""
        return None

    def extract_leading_code_fragment(self, text: str) -> tuple[str, str] | None:
        patterns = [
            r"^([A-Za-z_][A-Za-z0-9_]*\))(.*)$",
            r"^(\([A-Za-z_][A-Za-z0-9_,\s]*\))(.*)$",
            r"^(print\([^)]*\))(.*)$",
        ]
        for pattern in patterns:
            match = re.match(pattern, text)
            if not match:
                continue
            code = match.group(1).strip()
            tail = match.group(2).strip()
            if not tail:
                return code, ""
            if re.search(r"[\u4e00-\u9fff]", tail) or tail.startswith(("「", "[", "【")) or re.fullmatch(r"[A-Za-z_]{2,24}", tail):
                return code, tail
        return None

    def split_sentence_and_code(self, text: str) -> tuple[str, str, str] | None:
        language_prefixes = ("python", "javascript", "typescript", "bash", "shell", "sql", "json", "html", "css")
        lowered = text.lower()
        code_markers = ("def ", "class ", "from ", "import ", "print(", "for ", "while ", "if ", "return ", "=")

        for prefix in language_prefixes:
            marker = f"。{prefix}"
            idx = lowered.find(marker)
            if idx != -1:
                plain = text[: idx + 1].strip()
                code = text[idx + 1 + len(prefix):].strip()
                if self.looks_like_code(code):
                    return plain, code, prefix

        punctuation_positions = [m.end() for m in re.finditer(r"[。！？：:]\s*", text)]
        for split_at in punctuation_positions:
            plain = text[:split_at].strip()
            code = text[split_at:].strip()
            if not code:
                continue
            lowered_code = code.lower()
            language = "text"
            for prefix in language_prefixes:
                if lowered_code.startswith(prefix):
                    suffix = code[len(prefix):].strip()
                    if re.fullmatch(r"[A-Za-z_]{1,8}", suffix):
                        return plain, suffix, prefix
                    code = suffix
                    language = prefix
                    break
            if any(lowered_code.startswith(marker.strip()) for marker in code_markers) or self.looks_like_code_start(code):
                return plain, code, language

        return None

    def looks_like_code(self, text: str) -> bool:
        sample = text.strip()
        if len(sample) < 12:
            return False

        code_markers = [
            "def", "class", "return", "print(", "import ", "from ", "SELECT", "INSERT",
            "{", "}", "=>", "();", "</", "function", "const ", "let ", "var ", "#!/bin/",
        ]
        marker_hits = sum(1 for marker in code_markers if marker.lower() in sample.lower())
        symbol_hits = sum(sample.count(symbol) for symbol in ["(", ")", "{", "}", ":", ";", "[", "]", "="])
        return marker_hits >= 1 and symbol_hits >= 2

    def looks_like_code_start(self, text: str) -> bool:
        sample = text.strip()
        if not sample:
            return False
        if self.looks_like_code(sample):
            return True

        permissive_patterns = [
            r"^[A-Za-z_][A-Za-z0-9_]*\s*=",
            r"^def\s+[A-Za-z_]",
            r"^class\s+[A-Za-z_]",
            r"^from\s+[A-Za-z_]",
            r"^import\s+[A-Za-z_]",
            r"^for\s+[A-Za-z_]",
            r"^if\s+[A-Za-z_]",
            r"^while\s+[A-Za-z_]",
            r"^print\(",
            r"^\{",
            r"^\[",
        ]
        return any(re.search(pattern, sample) for pattern in permissive_patterns)

    def prettify_code_block(self, text: str) -> str:
        code = text.strip()
        if not code:
            return code

        code = self.repair_broken_code_lines(code)
        code = re.sub(r"^(python|javascript|typescript|bash|shell|sql|json|html|css)\s*", "", code, flags=re.IGNORECASE)
        code = re.sub(r"\bfrom([A-Za-z_])", r"from \1", code)
        code = re.sub(r"\bimport([A-Za-z_])", r"import \1", code)
        code = re.sub(r"\bdef([A-Za-z_])", r"def \1", code)
        code = re.sub(r"\bclass([A-Za-z_])", r"class \1", code)
        code = re.sub(r"\breturn([A-Za-z_(\"'])", r"return \1", code)
        code = re.sub(r"\bprint\(", r"print(", code)
        code = re.sub(r"\byield([A-Za-z_])", r"yield \1", code)
        code = re.sub(r"([A-Za-z0-9_])=([A-Za-z0-9_\[\(\"])", r"\1 = \2", code)
        code = re.sub(r"=\s*set\(", "= set(", code)
        code = re.sub(r"\bfor([A-Za-z_])", r"for \1", code)
        code = re.sub(r"\bin(?=\s+[A-Za-z_])", "in", code)
        code = re.sub(r'("[^"\n]+")in\b', r'\1 in', code)
        code = re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)inenumerate\(", r"\1 in enumerate(", code)
        code = re.sub(r"\binrange\(", r"in range(", code)
        code = re.sub(r"\binnumbers\b", r"in numbers", code)
        code = re.sub(r"\bifn\b", r"if n", code)
        code = re.sub(r"\bif([A-Za-z_])", r"if \1", code)
        code = re.sub(r"\btry:return\b", "try:\nreturn", code)
        code = re.sub(r"\bexcept([A-Za-z_])", r"except \1", code)
        code = re.sub(r"\bdatetimeimportdatetime\b", "datetime import datetime", code)
        code = re.sub(r"\bfromdatetime\b", "from datetime", code)
        code = re.sub(r"([>\]])print\(", r"\1\nprint(", code)
        code = re.sub(r"([A-Za-z0-9_\]\)])(print\()", r"\1\n\2", code)
        code = re.sub(r'(?<=[\]"\')])([A-Za-z_][A-Za-z0-9_]*)\s*=', r"\n\1 =", code)
        code = re.sub(r"(?<=\d)([A-Za-z_][A-Za-z0-9_]*)\s*=", r"\n\1 =", code)
        code = re.sub(r"(?<=[\]\"\')])for\s+", "\nfor ", code)
        code = re.sub(r"(?<=[\]\"\')])if\s+", "\nif ", code)
        code = re.sub(r"(?<=[\]\"\')])while\s+", "\nwhile ", code)
        code = re.sub(r"(?<=\))print\(", "\nprint(", code)
        code = re.sub(r"(?<=[\]\)\"'])([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\[", r"\n\1 = [", code)

        replacements = [
            (r"(?<!^)(class\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(def\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(for\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(while\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(if\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(elif\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(else:)", r"\n\1"),
            (r"(?<!^)(try:)", r"\n\1"),
            (r"(?<!^)(except\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(return\b)", r"\n\1"),
            (r"(?<!^)(print\()", r"\n\1"),
            (r"(?<!^)(from\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(import\s+[A-Za-z_])", r"\n\1"),
            (r"(?<!^)(yield\s+[A-Za-z_])", r"\n\1"),
        ]
        for pattern, repl in replacements:
            code = re.sub(pattern, repl, code)
        code = re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)\(", r"\1(", code)
        code = self.prettify_python_structures(code)
        code = re.sub(r"\n{3,}", "\n\n", code)
        return code.strip()

    def repair_broken_code_lines(self, code: str) -> str:
        raw_lines = [line.rstrip() for line in code.split("\n")]
        if not raw_lines:
            return code

        merged: list[str] = []
        index = 0
        while index < len(raw_lines):
            current = raw_lines[index].strip()
            if not current:
                merged.append("")
                index += 1
                continue

            next_index = index + 1
            skipped_blank = False
            if next_index < len(raw_lines) and not raw_lines[next_index].strip():
                if next_index + 1 < len(raw_lines):
                    next_index += 1
                    skipped_blank = True

            if next_index < len(raw_lines):
                nxt = raw_lines[next_index].strip()
                if re.fullmatch(r"[A-Za-z_]", current) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", nxt):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if re.fullmatch(r"[A-Za-z_]{1,8}", current) and nxt.startswith("("):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if current.endswith(("print", "set", "enumerate", "range", "append", "extend")) and nxt.startswith("("):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=\s*set$", current) and nxt.startswith("("):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if current.endswith("in") and re.match(r"^[A-Za-z_][A-Za-z0-9_]*[)\]]?$", nxt):
                    merged.append(current + " " + nxt)
                    index = next_index + 1
                    continue
                if "(" in current and re.match(r"^_[A-Za-z_][A-Za-z0-9_]*[)\]]?$", nxt):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if "(" in current and not any(ch in current for ch in [")", "]", "}"]) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*[)\]]?$", nxt):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if re.fullmatch(r"[A-Za-z_]{1,8}", current) and re.match(r"^[A-Za-z_]{1,24}(\(|\s*=)", nxt):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if re.search(r"[A-Za-z_]$", current) and re.match(r"^[A-Za-z_]{1,24}\(", nxt):
                    merged.append(current + nxt)
                    index = next_index + 1
                    continue
                if current.endswith("=") and re.match(r"^\d+\):$", nxt):
                    merged.append(current + " " + nxt)
                    index = next_index + 1
                    continue

            merged.append(current)
            index += 1

        repaired = "\n".join(merged)
        repaired = re.sub(r"(?m)^([A-Za-z_])\n([A-Za-z_][A-Za-z0-9_]*\s*=)", r"\1\2", repaired)
        repaired = re.sub(r"(?m)^([A-Za-z_])\n([A-Za-z_][A-Za-z0-9_]*\()", r"\1\2", repaired)
        repaired = re.sub(r"(?m)\b(print|set|enumerate|range|append|extend)\n\(", r"\1(", repaired)
        repaired = re.sub(r"(?m)\b([A-Za-z_][A-Za-z0-9_]*)\n\(", r"\1(", repaired)
        repaired = re.sub(r"(?m)\bprin\nt\(", "print(", repaired)
        repaired = re.sub(r"(?m)\benumerat\ne\(", "enumerate(", repaired)
        repaired = re.sub(r"(?m)\b(\d+)in\n([A-Za-z_][A-Za-z0-9_]*)", r"\1 in \2", repaired)
        repaired = re.sub(r"(?m)\b(\d+)in([A-Za-z_][A-Za-z0-9_]*)", r"\1 in \2", repaired)
        repaired = re.sub(r'print\(([^)\n]*)\n_([A-Za-z_][A-Za-z0-9_]*\))', r'print(\1_\2', repaired)
        return repaired

    def prettify_python_structures(self, code: str) -> str:
        lines = code.split("\n")
        output: list[str] = []

        for line in lines:
            stripped = line.strip()

            dict_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*\s*=\s*)\{(.+)\}$", stripped)
            if dict_match:
                prefix = dict_match.group(1)
                body = dict_match.group(2).strip()
                items = [item.strip() for item in body.split(",") if item.strip()]
                if len(items) >= 2:
                    output.append(f"{prefix}{{")
                    for item in items:
                        suffix = "," if not item.endswith(",") else ""
                        output.append(f'    {item}{suffix}')
                    output.append("}")
                    continue

            list_comp_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*\s*=\s*\[)(.+)\]$", stripped)
            if list_comp_match:
                body = list_comp_match.group(2)
                body = re.sub(r"\s+for\s+", " for ", body)
                body = re.sub(r"\s+in\s+", " in ", body)
                body = re.sub(r"\s+if\s+", " if ", body)
                output.append(f"{list_comp_match.group(1)}{body}]")
                continue

            print_match = re.match(r"^(print\()(.+)(\))$", stripped)
            if print_match and "{" in stripped:
                inner = print_match.group(2).strip()
                inner = re.sub(r",\s*", ", ", inner)
                output.append(f"{print_match.group(1)}{inner}{print_match.group(3)}")
                continue

            output.append(line)

        return "\n".join(output)

    def looks_like_code_continuation(self, text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        if self.is_code_block_terminator(stripped):
            return False
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", stripped):
            return True
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\)$", stripped):
            return True
        if re.match(r"^\([A-Za-z_][A-Za-z0-9_,\s]*\)$", stripped):
            return True
        if re.match(r"^\d+\):$", stripped):
            return True
        if re.match(r"^(for|if|while|return|yield|print|from|import|def|class|elif|else|except|try)\b", stripped):
            return True
        if self.looks_like_code(stripped):
            return True
        continuation_prefixes = ("(", ")", "[", "]", "{", "}", ".", ",", "\"", "'")
        if stripped.startswith(continuation_prefixes):
            return True
        compact = stripped.lower()
        if any(token in compact for token in (
            "print(", "return", "datetime", "numbers", "positive_numbers", "self.",
            "def ", "class ", "enumerate(", "range(", "items()", "append(", "extend(",
            "index,", "module", "config", "merged", "doubled", "settings", "platform",
        )):
            return True
        return False

    def is_code_block_terminator(self, text: str) -> bool:
        stripped = text.strip()
        if not stripped:
            return False
        if re.match(r"^第[一二三四五六七八九十0-9]+段说明[:：]", stripped):
            return True
        if self.looks_like_prose_line(stripped):
            return True
        return False

    def looks_like_prose_line(self, text: str) -> bool:
        cjk_chars = re.findall(r"[\u4e00-\u9fff]", text)
        cjk_count = len(cjk_chars)
        if cjk_count == 0:
            return False

        strong_code_prefixes = [
            r"^[A-Za-z_][A-Za-z0-9_]*\s*=",
            r"^(def|class|for|if|while|return|yield|print|from|import|try|except)\b",
            r"^[\[\]{}()\"']+$",
        ]
        if any(re.search(pattern, text) for pattern in strong_code_prefixes):
            return False

        prose_signals = [
            "。", "，", "：", "；", "“", "”", "这里", "如何", "用于", "通常", "说明",
            "例如", "如果", "会把", "会将", "就是", "表示", "这段代码", "上面这段", "用来",
        ]
        if any(signal in text for signal in prose_signals):
            return True

        code_symbol_hits = sum(text.count(symbol) for symbol in ["=", "(", ")", "[", "]", "{", "}", ":", ";"])
        if cjk_count >= 8 and code_symbol_hits <= 6:
            return True

        return cjk_count >= 6

    def clean_reply_noise(self, text: str) -> str:
        cleaned_lines: list[str] = []
        for raw_line in text.split("\n"):
            line = raw_line.rstrip()
            compact = line.strip().lower()
            if not compact:
                cleaned_lines.append("")
                continue
            if compact.startswith("telegram helper"):
                continue
            if compact.startswith("reply ready"):
                continue
            if compact.startswith("incoming message"):
                continue
            if compact in {"shell", "zsh", "terminal", "终端"}:
                continue
            cleaned_lines.append(line)
        cleaned = "\n".join(cleaned_lines)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
        return cleaned

    def render_telegram_html(self, text: str) -> str:
        parts: list[str] = []
        code_pattern = re.compile(r"```([A-Za-z0-9_+-]+)?\n?(.*?)```", re.DOTALL)
        last_end = 0

        for match in code_pattern.finditer(text):
            plain = text[last_end:match.start()]
            if plain:
                parts.append(self.render_html_plain_segment(plain))
            language = (match.group(1) or "").strip().lower()
            code = (match.group(2) or "").strip("\n")
            escaped_code = html.escape(code if code else "(空)")
            if language:
                parts.append(f'<pre><code class="language-{html.escape(language)}">{escaped_code}</code></pre>')
            else:
                parts.append(f"<pre>{escaped_code}</pre>")
            last_end = match.end()

        tail = text[last_end:]
        if tail:
            parts.append(self.render_html_plain_segment(tail))

        rendered = "".join(parts).strip()
        return rendered or html.escape(text)

    def render_html_plain_segment(self, text: str) -> str:
        lines = text.split("\n")
        output: list[str] = []
        quote_buffer: list[str] = []

        def flush_quote_buffer() -> None:
            if not quote_buffer:
                return
            body = "\n".join(quote_buffer)
            output.append(f"<blockquote>{html.escape(body)}</blockquote>")
            quote_buffer.clear()

        for raw_line in lines:
            stripped = raw_line.strip()
            if stripped.startswith(">"):
                quote_buffer.append(stripped.lstrip(">").strip())
                continue

            flush_quote_buffer()

            if stripped.startswith("## "):
                output.append(f"<b>{html.escape(stripped[3:].strip())}</b>")
                continue

            escaped = html.escape(raw_line)
            escaped = re.sub(r"`([^`\n]+)`", lambda m: f"<code>{html.escape(m.group(1))}</code>", escaped)
            escaped = re.sub(r"「([^」\n]+)」", lambda m: f"<code>{html.escape(m.group(1))}</code>", escaped)
            escaped = re.sub(r"【([^】]+)】", lambda m: f"<b>{html.escape(m.group(1))}</b>", escaped)
            output.append(escaped)

        flush_quote_buffer()
        return "\n".join(output)

    def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        self.api("sendChatAction", {"chat_id": chat_id, "action": action})

    def should_send_visual_reply(self, user_text: str, reply: str) -> bool:
        mode = (self.telegram_visual_mode or "auto").lower()
        if mode == "off":
            return False
        if mode == "always":
            return True

        keywords = [
            "代码", "代码块", "markdown", "表格", "python", "sql", "json", "yaml",
            "html", "shell", "bash", "javascript", "typescript", "字典", "列表",
        ]
        lowered_user = user_text.lower()
        lowered_reply = reply.lower()
        if any(keyword in user_text or keyword in lowered_user for keyword in keywords):
            return True
        return "```" in reply or any(token in lowered_reply for token in ("def ", "class ", "print(", "{", "=>"))

    def capture_codex_thread_screenshot(self) -> str:
        bounds_cmd = """
osascript - <<'APPLESCRIPT'
tell application "System Events"
  tell process "Codex"
    set frontmost to true
    delay 0.2
    tell front window
      set p to position
      set s to size
      return (item 1 of p as text) & "," & (item 2 of p as text) & "," & (item 1 of s as text) & "," & (item 2 of s as text)
    end tell
  end tell
end tell
APPLESCRIPT
"""
        result = subprocess.run(
            bounds_cmd,
            shell=True,
            check=False,
            capture_output=True,
            text=True,
            cwd=self.codex_cwd,
        )
        if result.returncode != 0 or not result.stdout.strip():
            raise BotError(f"Failed to read Codex window bounds: {(result.stderr or result.stdout).strip()}")

        try:
            x_str, y_str, width_str, height_str = result.stdout.strip().split(",")
            x = int(float(x_str))
            y = int(float(y_str))
            width = int(float(width_str))
            height = int(float(height_str))
        except ValueError as exc:
            raise BotError(f"Unexpected Codex window bounds: {result.stdout.strip()}") from exc

        left = x + int(width * 0.30)
        top = y + 60
        capture_width = max(200, width - int(width * 0.32) - 20)
        capture_height = max(200, height - 120)

        fd, output_path = tempfile.mkstemp(prefix="codex-thread-", suffix=".png")
        os.close(fd)
        capture_cmd = [
            "screencapture",
            "-x",
            "-R",
            f"{left},{top},{capture_width},{capture_height}",
            output_path,
        ]
        shot = subprocess.run(
            capture_cmd,
            check=False,
            capture_output=True,
            text=True,
            cwd=self.codex_cwd,
        )
        if shot.returncode != 0 or not os.path.exists(output_path):
            try:
                os.remove(output_path)
            except OSError:
                pass
            raise BotError(f"Failed to capture Codex screenshot: {(shot.stderr or shot.stdout).strip()}")
        return output_path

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

    def codex_ui_reply(self, chat_id: int, message_id: int | None, user_text: str) -> str:
        prompt = user_text.strip()

        with tempfile.NamedTemporaryFile(prefix="codex-ui-relay-", suffix=".txt", delete=False, mode="w", encoding="utf-8") as prompt_file:
            prompt_file.write(prompt)
            prompt_path = prompt_file.name

        if self.ghost_cli_bin:
            cmd = [self.ghost_cli_bin]
        elif os.path.isfile(os.path.join(self.codex_cwd, ".build/debug/ghost")):
            cmd = [os.path.join(self.codex_cwd, ".build/debug/ghost")]
        else:
            cmd = ["swift", "run", "ghost"]

        cmd += [
            "codex-relay",
            "--prompt-file",
            prompt_path,
            "--app",
            self.codex_ui_app,
            "--timeout",
            str(self.codex_ui_timeout),
            "--send-mode",
            self.codex_ui_send_mode,
        ]
        if self.codex_ui_thread_title:
            cmd += ["--thread-title", self.codex_ui_thread_title]

        try:
            result = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=self.codex_ui_timeout + 60,
                env={**os.environ, **self.proxy_env},
                cwd=self.codex_cwd,
            )
        except subprocess.TimeoutExpired as exc:
            raise BotError(f"Codex UI relay timed out: {exc}") from exc
        finally:
            try:
                os.remove(prompt_path)
            except OSError:
                pass

        if result.returncode != 0 and not result.stdout.strip():
            stderr = (result.stderr or "").strip()
            raise BotError(f"Codex UI relay failed: {stderr}")

        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            stderr = (result.stderr or "").strip()
            raise BotError(f"Invalid Codex UI relay output: {stderr or result.stdout}") from exc

        if not payload.get("success"):
            error = payload.get("error") or "Unknown Codex UI relay failure"
            suggestion = payload.get("suggestion")
            if suggestion:
                raise BotError(f"{error}. {suggestion}")
            raise BotError(error)

        data = payload.get("data") or {}
        reply = (data.get("reply") or "").strip()
        if not reply:
            raise BotError("Codex UI relay returned an empty reply")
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
        print(
            f"Incoming message chat_id={chat_id} message_id={message_id} mode={self.reply_mode}: {text[:120]}",
            flush=True,
        )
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
        photo_path: str | None = None
        try:
            if self.reply_mode == "codex":
                reply = self.codex_reply(text)
            elif self.reply_mode == "codex_ui":
                reply = self.codex_ui_reply(chat_id, message_id, text)
            elif self.reply_mode == "openai":
                reply = self.openai_reply(chat_id, text)
            else:
                reply = f"Echo: {text}"
            print(
                f"Reply ready chat_id={chat_id} message_id={message_id}: {reply[:120]}",
                flush=True,
            )
            if self.reply_mode == "codex_ui" and self.should_send_visual_reply(text, reply):
                photo_path = self.capture_codex_thread_screenshot()
                print(
                    f"Visual reply captured chat_id={chat_id} message_id={message_id}: {photo_path}",
                    flush=True,
                )
        except Exception as exc:  # noqa: BLE001
            reply = f"Reply failed: {exc}"
            print(
                f"Reply failed chat_id={chat_id} message_id={message_id}: {exc}",
                flush=True,
            )
        finally:
            stop_event.set()
            indicator_thread.join(timeout=0.2)

        try:
            if photo_path:
                self.send_photo(chat_id, photo_path, reply_to_message_id=message_id)
            else:
                self.send_message(chat_id, reply, message_id)
        finally:
            if photo_path:
                try:
                    os.remove(photo_path)
                except OSError:
                    pass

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
