"""The gateway's rules, free of Django: references, callback URLs, signatures and when to try again."""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import timedelta
from urllib.parse import urlsplit

from .errors import Rejected

_REFERENCE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,99}$")
MOST_ATTEMPTS = 8
SIGNATURE_HEADER = "X-Siliconie-Signature"
EVENT_HEADER = "X-Siliconie-Event"


def clean_reference(value: str) -> str:
    reference = (value or "").strip()
    if not _REFERENCE.match(reference):
        raise Rejected("reference", "invalid_reference")
    return reference


def callback_url(value: str, *, allow_http: bool = False) -> str:
    """An https URL (http only when allowed, for development)."""
    url = (value or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in (("https", "http") if allow_http else ("https",)) or not parts.hostname:
        raise Rejected("callback_url", "invalid_callback_url")
    return url


def return_url(value: str) -> str:
    """Where a card checkout sends the payer back: an https address of the client's, or nothing."""
    url = (value or "").strip()
    if not url:
        return ""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or len(url) > 500:
        raise Rejected("return_url", "invalid_return_url")
    return url


def method(value: str) -> str:
    """How the payer pays: mobile money (the default) or a card."""
    chosen = (value or "mobile_money").strip().lower()
    if chosen not in ("mobile_money", "card"):
        raise Rejected("method", "invalid_gateway_method")
    return chosen


def signature(secret: str, timestamp: int, body: bytes) -> str:
    """``t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<body>">``. The client recomputes it with the same secret,
    and refuses an old timestamp."""
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify(secret: str, header: str, body: bytes) -> bool:
    try:
        parts = dict(item.split("=", 1) for item in header.split(","))
        expected = signature(secret, int(parts["t"]), body)
    except (KeyError, ValueError):
        return False
    return hmac.compare_digest(expected, header)


def wait_before(attempt: int) -> timedelta:
    """How long to wait after a failed attempt: 1, 2, 4, 8… minutes, at most six hours."""
    return min(timedelta(minutes=2 ** max(attempt - 1, 0)), timedelta(hours=6))


def answered(status: int | None) -> bool:
    return status is not None and 200 <= status < 300
