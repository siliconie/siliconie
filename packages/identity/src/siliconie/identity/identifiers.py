"""Identifiers people sign in with: email addresses and phone numbers, normalised so each has one spelling."""
from __future__ import annotations

import re

from siliconie.kernel import Invalid

_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_PHONE = re.compile(r"^\+[1-9]\d{6,14}$")


def normalise(raw: str) -> tuple[str, str]:
    """``(kind, value)`` for an email address or an international phone number; Invalid otherwise."""
    text = (raw or "").strip()
    if "@" in text:
        value = text.lower()
        if len(value) <= 320 and _EMAIL.match(value):
            return "email", value
    else:
        value = re.sub(r"[\s\-().]", "", text)
        if _PHONE.match(value):
            return "phone", value
    raise Invalid(fields={"identifier": "identifier_expected"})


def channel(kind: str) -> str:
    return "email" if kind == "email" else "sms"


def deliverable(kind: str) -> None:
    """Refuse an identifier nothing can send a code to, such as a phone number with no SMS channel installed."""
    from siliconie.kernel import ConfigurationError
    from siliconie.kernel.delivery import channel_for

    try:
        channel_for(channel(kind))
    except ConfigurationError:
        raise Invalid(fields={"identifier": "channel_unavailable"}) from None
