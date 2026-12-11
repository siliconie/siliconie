"""Talking to Flutterwave: an OAuth token kept in the kernel's cache, and one JSON request at a time. Secrets,
tokens and numbers are never logged."""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from siliconie.kernel import registry

from ..domain import rules
from ..domain.rules import Account

TIMEOUT = 25  # shorter than a web worker's, so a slow charge is checked later rather than cut off


class Failed(Exception):
    """Flutterwave answered with an error: ``status`` is the HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def request(method: str, url: str, body: Any = None, headers: dict[str, str] | None = None,
            form: bool = False) -> tuple[int, Any]:
    """Send one request; answers the status and the JSON (or text) that came back."""
    if body is None:
        data, kind = None, {}
    elif form:
        data, kind = urllib.parse.urlencode(body).encode(), {"Content-Type": "application/x-www-form-urlencoded"}
    else:
        data, kind = json.dumps(body).encode(), {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Accept": "application/json", **kind, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as answer:  # noqa: S310 - https by Account.complete
            status, raw = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, raw.decode("utf-8", "replace")


def token(account: Account, *, fresh: bool = False) -> str:
    cache = registry.one("kernel.cache")
    key = "flutterwave:token:" + hashlib.sha256(f"{account.token_url}|{account.client_id}".encode()).hexdigest()[:32]
    if not fresh:
        kept = cache.get(key)
        if kept:
            return str(kept)
    status, answer = request("POST", account.token_url, {"client_id": account.client_id,
                                                         "client_secret": account.client_secret,
                                                         "grant_type": "client_credentials"}, form=True)
    value = answer.get("access_token") if isinstance(answer, dict) else None
    if status != 200 or not value:
        raise Failed(status, rules.message_of(answer) or "No access token.")
    expires = answer.get("expires_in")
    keep = int(expires) - 60 if isinstance(expires, (int, float)) else 0
    if keep > 0:
        cache.set(key, str(value), keep)
    return str(value)


def standard(account: Account, method: str, path: str, body: Any = None) -> tuple[int, Any]:
    """A request to the v3 API the hosted checkout lives on, with the account's secret key."""
    return request(method, account.standard_url + path, body, {"Authorization": f"Bearer {account.secret_key}"})


def call(account: Account, method: str, path: str, body: Any = None, idempotency: str = "") -> tuple[int, Any]:
    """An authorised request; a token Flutterwave no longer takes is fetched again once."""
    for fresh in (False, True):
        headers = {"Authorization": f"Bearer {token(account, fresh=fresh)}"}
        if idempotency:
            headers["X-Idempotency-Key"] = rules.key(idempotency)
        status, answer = request(method, account.base_url + path, body, headers)
        if status != 401:
            return status, answer
    return status, answer
