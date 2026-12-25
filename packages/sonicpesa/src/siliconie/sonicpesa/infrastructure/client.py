"""Talking to SonicPesa: one JSON request at a time. Keys are never logged."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from ..domain import rules
from ..domain.rules import Account

TIMEOUT = 30


class Failed(Exception):
    """SonicPesa answered with a server error, or not at all."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def request(url: str, body: Any, headers: dict[str, str]) -> tuple[int, Any]:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Accept": "application/json", "Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as answer:  # noqa: S310 - https by Account.complete
            status, raw = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, raw.decode("utf-8", "replace")


def call(account: Account, operation: str, payload: dict[str, Any], reference: str = "") -> tuple[int, Any]:
    return request(f"{account.base_url}/{operation}", payload, rules.headers(account, operation, reference))
