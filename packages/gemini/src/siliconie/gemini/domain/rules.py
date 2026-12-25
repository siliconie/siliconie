"""The Gemini API, free of the network: what to send and how to read what comes back."""
from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

LIVE = "https://generativelanguage.googleapis.com"


@dataclass(frozen=True)
class Account:
    key: str
    model: str
    base_url: str

    @property
    def complete(self) -> bool:
        return bool(self.key and self.model and (self.base_url or LIVE).startswith("https://"))


def call(account: Account, ask: Any) -> tuple[str, dict[str, str], dict[str, Any]]:
    body = {"systemInstruction": {"parts": [{"text": ask.system}]},
            "contents": [{"role": "user", "parts": [*({"inlineData": {"mimeType": kind,
                                                                      "data": base64.b64encode(data).decode("ascii")}}
                                                       for kind, data in getattr(ask, "images", ()) or ()),
                                                     {"text": ask.prompt}]}],
            "generationConfig": {"maxOutputTokens": ask.max_tokens}}
    url = f"{account.base_url or LIVE}/v1beta/models/{quote(account.model, safe='.-_')}:generateContent"
    return url, {"x-goog-api-key": account.key}, body


def read(data: dict[str, Any]) -> tuple[str, str, int, int, str]:
    usage = data.get("usageMetadata") or {}
    tokens = (int(usage.get("promptTokenCount") or 0), int(usage.get("candidatesTokenCount") or 0))
    model = str(data.get("modelVersion") or "")
    if (data.get("promptFeedback") or {}).get("blockReason"):
        return "", model, *tokens, "refused"
    first = (data.get("candidates") or [{}])[0] or {}
    reason = first.get("finishReason")
    text = "".join(p.get("text", "") for p in (first.get("content") or {}).get("parts") or []
                   if isinstance(p, dict) and not p.get("thought"))
    stop = ("refused" if reason in ("SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII")
            else "cut_off" if reason == "MAX_TOKENS" else "done")
    return (text if stop != "refused" else ""), model, *tokens, stop


def why(status: int, data: Any) -> str:
    """A short reason for a failed call, without the text or the key."""
    if status == 0:
        return f"unreachable: {data}"[:200]
    message = ""
    if isinstance(data, dict):
        err = data.get("error")
        message = str(err.get("message") or err.get("type") or "") if isinstance(err, dict) else str(err or "")
    return f"HTTP {status} {message}".strip()[:200]
