"""SMTP mail's rules: what a sender address looks like."""
from __future__ import annotations

import re

_ADDRESS = re.compile(r"^[^@\s<>]{1,64}@[^@\s<>]{1,255}\.[^@\s<>]{2,}$")
_NAMED = re.compile(r"^(?P<name>[^<>\r\n]{1,100}?)\s*<(?P<address>[^<>\s]+)>$")


def sender(value: str) -> str | None:
    """A sender such as ``hello@bakery.co.tz`` or ``Amina Bakery <hello@bakery.co.tz>``; None when it is empty
    or not an address (the server's own sender is used then)."""
    value = (value or "").strip()
    if not value or "\n" in value or "\r" in value:
        return None
    named = _NAMED.match(value)
    address = named.group("address") if named else value
    return value if _ADDRESS.match(address) else None
