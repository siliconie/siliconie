"""Claude's Messages API, free of the network: what to send and how to read what comes back."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any

LIVE = "https://api.anthropic.com"
VERSION = "2026-10-21"
FALLBACKS = "server-side-fallback-2026-07-01"
EFFORTS = ("low", "medium", "high")


@dataclass(frozen=True)
class Account:
    key: str
    model: str
    base_url: str
    effort: str = "medium"

    @property
    def complete(self) -> bool:
        return bool(self.key and self.model and (self.base_url or LIVE).startswith("https://"))


def call(account: Account, ask: Any) -> tuple[str, dict[str, str], dict[str, Any]]:
    headers = {"x-api-key": account.key, "anthropic-version": VERSION, "anthropic-beta": FALLBACKS}
    body = {"model": account.model, "max_tokens": ask.max_tokens, "system": ask.system,
            "messages": [{"role": "user", "content": content(ask)}],
            "output_config": {"effort": account.effort if account.effort in EFFORTS else "medium"},
            "fallbacks": "default"}  # when Claude declines, the API may answer with a model that can help
    return f"{account.base_url or LIVE}/v1/messages", headers, body


def content(ask: Any) -> Any:
    """The prompt, with any images first as base64 image blocks."""
    images = getattr(ask, "images", ()) or ()
    if not images:
        return ask.prompt
    return [*({"type": "image", "source": {"type": "base64", "media_type": kind,
                                         "data": base64.b64encode(data).decode("ascii")}} for kind, data in images),
            {"type": "text", "text": ask.prompt}]


def read(data: dict[str, Any]) -> tuple[str, str, int, int, str]:
    reason = data.get("stop_reason")
    text = "".join(b.get("text", "") for b in data.get("content") or [] if isinstance(b, dict)
                   and b.get("type") == "text")
    usage = data.get("usage") or {}
    stop = "refused" if reason == "refusal" else "cut_off" if reason == "max_tokens" else "done"
    return (text if stop != "refused" else "", str(data.get("model") or ""), int(usage.get("input_tokens") or 0),
            int(usage.get("output_tokens") or 0), stop)


def why(status: int, data: Any) -> str:
    """A short reason for a failed call, without the text or the key."""
    if status == 0:
        return f"unreachable: {data}"[:200]
    message = ""
    if isinstance(data, dict):
        err = data.get("error")
        message = str(err.get("message") or err.get("type") or "") if isinstance(err, dict) else str(err or "")
    return f"HTTP {status} {message}".strip()[:200]
