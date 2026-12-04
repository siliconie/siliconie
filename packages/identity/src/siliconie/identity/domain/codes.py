"""Random tokens and codes, and comparing them in constant time."""
from __future__ import annotations

import hmac
import secrets

KEY_PREFIX = "sk_"  # an API key of a service account
TOKEN_PREFIX = "pat_"  # a person's own access token


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_code(digits: int = 6) -> str:
    return f"{secrets.randbelow(10 ** digits):0{digits}d}"


def new_key(prefix: str = KEY_PREFIX) -> tuple[str, str]:
    """A key and the start of it shown to tell keys apart."""
    key = prefix + new_token()
    return key, key[:len(prefix) + 7]


def new_recovery_codes(count: int = 10) -> list[str]:
    return [secrets.token_hex(5) for _ in range(count)]


def shown_recovery_code(code: str) -> str:
    return f"{code[:5]}-{code[5:]}"


def typed_recovery_code(text: str) -> str:
    return (text or "").strip().replace("-", "").lower()


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
