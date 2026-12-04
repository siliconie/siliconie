"""Time-based one-time passwords (RFC 6238): six digits, 30-second steps, SHA-1, as authenticator apps expect."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

STEP = 30
DIGITS = 6


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def code_at(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    number = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10 ** DIGITS:0{DIGITS}d}"


def verify(secret: str, code: str, *, at: float | None = None, last_counter: int = -1, window: int = 1) -> int | None:
    """The counter the code matches, within one step either side, and newer than ``last_counter`` so a code is
    never accepted twice; None when it does not match."""
    now = int((time.time() if at is None else at) // STEP)
    code = (code or "").strip()
    for counter in range(now - window, now + window + 1):
        if counter > last_counter and hmac.compare_digest(code_at(secret, counter), code):
            return counter
    return None


def uri(secret: str, account: str, issuer: str = "Siliconie") -> str:
    return (f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}"
            f"&digits={DIGITS}&period={STEP}")
