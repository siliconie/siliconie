"""Tokens, codes and the keyed hashes identity stores in their place."""
from __future__ import annotations

import hashlib
import hmac
import secrets


def keyed_hash(purpose: str, value: str) -> str:
    """A hash of ``value`` keyed with Django's SECRET_KEY, so a stored hash cannot be guessed back from a short
    value such as a six-digit code."""
    from django.conf import settings

    key = hashlib.sha256(f"siliconie.identity|{purpose}|{settings.SECRET_KEY}".encode()).digest()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_code(digits: int = 6) -> str:
    return f"{secrets.randbelow(10 ** digits):0{digits}d}"
