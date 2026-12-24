"""Talking to ChatGPT (OpenAI): one JSON request at a time. Keys and text are never logged."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

TIMEOUT = 120


def request(url: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
    """POST one request; answers the status and the JSON (or text) that came back. A network failure is status 0."""
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Accept": "application/json", "Content-Type": "application/json",
                                          **headers})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as answer:  # noqa: S310 - https by Account
            status, raw = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, str(getattr(exc, "reason", exc))[:200]
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, raw.decode("utf-8", "replace")[:500]
