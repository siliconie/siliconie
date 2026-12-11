"""Talking to Selcom: one signed JSON request at a time. Keys, secrets and numbers are never logged."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from ..domain import rules
from ..domain.rules import Account

TIMEOUT = 30


class Failed(Exception):
    """Selcom answered with an error, or not at all: ``status`` is the HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def request(method: str, url: str, body: Any = None, headers: dict[str, str] | None = None) -> tuple[int, Any]:
    """Send one request; answers the status and the JSON (or text) that came back."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Accept": "application/json", **({"Content-Type": "application/json"}
                                                                           if data is not None else {}),
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as answer:  # noqa: S310 - https by Account.complete
            status, raw = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, raw.decode("utf-8", "replace")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def post(account: Account, path: str, payload: dict[str, Any], fields: str) -> tuple[int, Any]:
    return request("POST", account.base_url + path, payload, rules.headers(account, _now(), payload, fields))


def get(account: Account, path: str, params: dict[str, Any], fields: str) -> tuple[int, Any]:
    url = f"{account.base_url}{path}?{urllib.parse.urlencode(params)}"
    return request("GET", url, None, rules.headers(account, _now(), params, fields))
