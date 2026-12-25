"""OpenAI's Chat Completions API, free of the network: what to send and how to read what comes back."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

LIVE = "https://api.openai.com"


@dataclass(frozen=True)
class Account:
    key: str
    model: str
    base_url: str

    @property
    def complete(self) -> bool:
        return bool(self.key and self.model and (self.base_url or LIVE).startswith("https://"))


def call(account: Account, ask: Any) -> tuple[str, dict[str, str], dict[str, Any]]:
    body = {"model": account.model, "max_completion_tokens": ask.max_tokens,
            "messages": [{"role": "system", "content": ask.system}, {"role": "user", "content": content(ask)}]}
    return f"{account.base_url or LIVE}/v1/chat/completions", {"Authorization": f"Bearer {account.key}"}, body


def content(ask: Any) -> Any:
    """The prompt, with any images first as data URLs."""
    images = getattr(ask, "images", ()) or ()
    if not images:
        return ask.prompt
    return [*({"type": "image_url", "image_url": {"url": f"data:{kind};base64,{base64.b64encode(data).decode('ascii')}"}}
              for kind, data in images), {"type": "text", "text": ask.prompt}]


def read(data: dict[str, Any]) -> tuple[str, str, int, int, str]:
    usage = data.get("usage") or {}
    tokens = (int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0))
    first = (data.get("choices") or [{}])[0] or {}
    message = first.get("message") or {}
    reason = first.get("finish_reason")
    refused = bool(message.get("refusal")) or reason == "content_filter"
    stop = "refused" if refused else "cut_off" if reason == "length" else "done"
    return ("" if refused else str(message.get("content") or "")), str(data.get("model") or ""), *tokens, stop


def why(status: int, data: Any) -> str:
    """A short reason for a failed call, without the text or the key."""
    if status == 0:
        return f"unreachable: {data}"[:200]
    message = ""
    if isinstance(data, dict):
        err = data.get("error")
        message = str(err.get("message") or err.get("type") or "") if isinstance(err, dict) else str(err or "")
    return f"HTTP {status} {message}".strip()[:200]
