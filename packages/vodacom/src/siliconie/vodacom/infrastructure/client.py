"""Talking to the M-Pesa OpenAPI: a session kept in the kernel's cache, and every call's bearer encrypted with
Vodacom's public key. Keys, sessions and numbers are never logged."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from siliconie.kernel import registry

from ..domain import rules
from ..domain.rules import Account

TIMEOUT = 30
PAYMENT_TIMEOUT = 60  # a C2B waits while the payer enters their PIN
SESSION_KEEP = 55 * 60


class Failed(Exception):
    """M-Pesa answered with an error: ``status`` is the HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


def request(method: str, url: str, body: Any = None, headers: dict[str, str] | None = None,
            timeout: int = TIMEOUT) -> tuple[int, Any]:
    """Send one request; answers the status and the JSON (or text) that came back."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Accept": "application/json", **({"Content-Type": "application/json"}
                                                                           if data is not None else {}),
                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as answer:  # noqa: S310 - https by Account.complete
            status, raw = answer.status, answer.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    try:
        return status, json.loads(raw or b"null")
    except ValueError:
        return status, raw.decode("utf-8", "replace")


def encrypt(public_key: str, text: str) -> str:
    """``text`` encrypted with Vodacom's public key (RSA, PKCS#1 v1.5), in base64. The key may be a PEM or the
    bare base64 the portal shows."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    raw = public_key.strip().replace("\\n", "\n")
    if "BEGIN" not in raw:
        body = re.sub(r"\s+", "", raw)
        raw = "-----BEGIN PUBLIC KEY-----\n" + "\n".join(body[i:i + 64] for i in range(0, len(body), 64)) \
            + "\n-----END PUBLIC KEY-----\n"
    try:
        key = serialization.load_pem_public_key(raw.encode())
    except (ValueError, TypeError):
        raise Failed(0, "The M-Pesa public key is not valid.") from None
    if not isinstance(key, rsa.RSAPublicKey):
        raise Failed(0, "The M-Pesa public key must be an RSA key.")
    return base64.b64encode(key.encrypt(text.encode(), padding.PKCS1v15())).decode()


def _cache_key(account: Account) -> str:
    who = hashlib.sha256(f"{account.base_url}|{account.api_key}".encode()).hexdigest()[:32]
    return f"vodacom:session:{who}"


def session(account: Account, *, fresh: bool = False) -> str:
    cache, key = registry.one("kernel.cache"), _cache_key(account)
    if not fresh:
        kept = cache.get(key)
        if kept:
            return str(kept)
    status, answer = request("GET", account.base_url + rules.SESSION_PATH,
                             headers={"Authorization": f"Bearer {encrypt(account.public_key, account.api_key)}",
                                      "Origin": account.origin})
    value = answer.get("output_SessionID") if isinstance(answer, dict) else None
    if status != 200 or rules.code_of(answer) != rules.OK or not value:
        raise Failed(status, rules.message_of(answer))
    cache.set(key, str(value), SESSION_KEEP)
    return str(value)


def call(account: Account, method: str, path: str, body: Any = None, params: dict[str, Any] | None = None,
         timeout: int = TIMEOUT) -> tuple[int, Any]:
    """An authorised request; a session M-Pesa no longer takes is fetched again once."""
    url = account.base_url + path + (f"?{urllib.parse.urlencode(params)}" if params else "")
    for fresh in (False, True):
        headers = {"Authorization": f"Bearer {encrypt(account.public_key, session(account, fresh=fresh))}",
                   "Origin": account.origin}
        status, answer = request(method, url, body, headers, timeout)
        if status not in (401, 403):
            return status, answer
    return status, answer


def status(account: Account, query_reference: str, shortcode: str) -> tuple[int, Any]:
    return call(account, "GET", rules.STATUS_PATH, params={
        "input_QueryReference": query_reference, "input_ServiceProviderCode": shortcode,
        "input_ThirdPartyConversationID": secrets.token_hex(16), "input_Country": account.country})
