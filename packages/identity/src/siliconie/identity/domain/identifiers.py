"""Identifiers people sign in with: email addresses and phone numbers, normalised so each has one spelling."""
from __future__ import annotations

import re

from .entities import EMAIL, PHONE
from .errors import Rejected

_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_PHONE = re.compile(r"^\+[1-9]\d{6,14}$")


def normalise(raw: str) -> tuple[str, str]:
    """``(kind, value)`` for an email address or an international phone number; Rejected otherwise."""
    text = (raw or "").strip()
    if "@" in text:
        value = text.lower()
        if len(value) <= 320 and _EMAIL.match(value):
            return EMAIL, value
    else:
        value = re.sub(r"[\s\-().]", "", text)
        if _PHONE.match(value):
            return PHONE, value
    raise Rejected("identifier", "identifier_expected")


def channel(kind: str) -> str:
    """The delivery channel that reaches an identifier of this kind."""
    return "email" if kind == EMAIL else "sms"


def code_method(kind: str) -> str:
    """The sign-in method that sends a code to an identifier of this kind."""
    return "email_code" if kind == EMAIL else "sms_code"
