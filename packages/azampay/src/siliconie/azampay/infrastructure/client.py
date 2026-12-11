"""Talking to AzamPay: one JSON request at a time, with a bearer token kept in the kernel's cache until shortly
before it expires. Tokens, secrets and phone numbers are never logged."""
from __future__ import annotations

import base64
import hashlib
import json
import urllib.error
import urllib.request
from typing import Any

from siliconie.kernel import plugin, registry

from ..application.ports import Api, Unreachable
from ..domain import rules
from ..domain.rules import Account

TIMEOUT = 30


class Failed(Exception):
    """AzamPay answered with an error: ``status`` is the HTTP status, ``message`` its words."""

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


def message_of(answer: Any) -> str:
    if isinstance(answer, dict):
        errors = answer.get("errors")
        if isinstance(errors, dict) and errors:
            first = next(iter(errors.values()))
            return str(first[0] if isinstance(first, list) and first else first)[:200]
        return str(answer.get("message") or answer.get("title") or "")[:200]
    return str(answer or "")[:200]


def _cache_key(account: Account) -> str:
    who = hashlib.sha256(f"{account.auth_url}|{account.client_id}|{account.app_name}".encode()).hexdigest()[:32]
    return f"azampay:token:{who}"


def token(account: Account, *, fresh: bool = False) -> str:
    cache, key = registry.one("kernel.cache"), _cache_key(account)
    if not fresh:
        kept = cache.get(key)
        if kept:
            return str(kept)
    status, answer = request("POST", account.auth_url + rules.TOKEN_PATH,
                             {"appName": account.app_name, "clientId": account.client_id,
                              "clientSecret": account.client_secret})
    if status != 200:
        raise Failed(status, message_of(answer))
    value, keep = rules.token_of(answer)
    if keep > 0:
        cache.set(key, value, keep)
    return value


def call(account: Account, method: str, url: str, body: Any = None) -> tuple[int, Any]:
    """An authorised request; a token AzamPay no longer takes is fetched again once."""
    for fresh in (False, True):
        headers = {"Authorization": f"Bearer {token(account, fresh=fresh)}"}
        if account.api_key:
            headers["X-API-Key"] = account.api_key
        status, answer = request(method, url, body, headers)
        if status != 401:
            return status, answer
    return status, answer


def public_key(checkout_url: str) -> str:
    """AzamPay's public key for checking callback signatures, kept for a day."""
    if not checkout_url.startswith("https://"):
        return ""
    cache = registry.one("kernel.cache")
    key = f"azampay:public_key:{hashlib.sha256(checkout_url.encode()).hexdigest()[:32]}"
    kept = cache.get(key)
    if kept:
        return str(kept)
    status, answer = request("GET", checkout_url + rules.PUBLIC_KEY_PATH)
    found = _pem_in(answer) if status == 200 else ""
    if found:
        cache.set(key, found, 86400)
    return found


def _pem_in(answer: Any) -> str:
    if isinstance(answer, str):
        return answer if "BEGIN PUBLIC KEY" in answer else ""
    if isinstance(answer, dict):
        for value in answer.values():
            found = _pem_in(value)
            if found:
                return found
    return ""


def verify(pem: str, signature: str, texts: list[bytes]) -> bool:
    """Whether ``signature`` (base64, RSA PKCS#1 v1.5 with SHA-256) signs one of ``texts`` with the key ``pem``."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    try:
        key = serialization.load_pem_public_key(pem.encode())
        raw = base64.b64decode(signature, validate=True)
    except (ValueError, TypeError):
        return False
    if not isinstance(key, rsa.RSAPublicKey):
        return False
    for text in texts:
        try:
            key.verify(raw, text, padding.PKCS1v15(), hashes.SHA256())
            return True
        except InvalidSignature:
            continue
    return False


def _checksum_key(text: str):
    """AzamPay's public key for the checksum: a PEM, or only its base64 body, as it is often emailed (in either
    the SubjectPublicKeyInfo or the older PKCS#1 form)."""
    from cryptography.hazmat.primitives import serialization

    text = text.replace("\\n", "\n").strip()
    if "BEGIN" in text:
        return serialization.load_pem_public_key(text.encode())
    der = base64.b64decode("".join(text.split()))
    try:
        return serialization.load_der_public_key(der)
    except ValueError:
        return serialization.load_der_public_key(_spki(der))


def _spki(pkcs1: bytes) -> bytes:
    """A PKCS#1 RSA public key wrapped as SubjectPublicKeyInfo."""
    def length(n: int) -> bytes:
        if n < 0x80:
            return bytes([n])
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        return bytes([0x80 | len(raw)]) + raw

    bits = b"\x03" + length(len(pkcs1) + 1) + b"\x00" + pkcs1
    inner = bytes.fromhex("300d06092a864886f70d0101010500") + bits
    return b"\x30" + length(len(inner)) + inner


def checksum(account: Account, body: dict[str, Any]) -> str:
    """The payout's checksum: Base64(RSA-PKCS#1 v1.5(SHA-512(the agreed fields joined))). Raises
    rules.BadChecksum when the key or the fields do not fit."""
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    text = rules.signing_string(body, account.checksum_fields, account.checksum_separator)
    try:
        key = _checksum_key(account.checksum_key)
    except (ValueError, TypeError):
        raise rules.BadChecksum("key") from None
    if not isinstance(key, rsa.RSAPublicKey):
        raise rules.BadChecksum("key")
    digest = hashlib.sha512(text.encode()).digest()
    return base64.b64encode(key.encrypt(digest, padding.PKCS1v15())).decode("ascii")


@plugin("http", default=True)
class HttpApi(Api):
    def call(self, account: Account, method: str, url: str, body: Any = None) -> tuple[int, Any]:
        try:
            return call(account, method, url, body)
        except (Failed, OSError, ValueError):
            raise Unreachable() from None
