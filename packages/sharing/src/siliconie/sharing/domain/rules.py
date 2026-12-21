"""Sharing's rules, apart from any storage."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta

from .entities import MAX_ID, MAX_NOTE, MAX_TYPE, USUAL_DAYS
from .errors import Rejected

_TYPE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_ID = re.compile(r"^[A-Za-z0-9_.:-]+$")
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")  # 32 random bytes


def subject_type(value: object) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_TYPE or not _TYPE.match(text):
        raise Rejected("type", "sharing_bad_type")
    return text


def subject_id(value: object) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_ID or not _ID.match(text):
        raise Rejected("id", "sharing_bad_id")
    return text


def note(value: object) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > MAX_NOTE:
        raise Rejected("note", "too_long")
    return text


def ends(value: datetime | None, now: datetime, most_days: int) -> datetime:
    """When a share ends: when asked, or after the usual time; never later than its place allows."""
    if value is None:
        return now + timedelta(days=min(USUAL_DAYS, most_days))
    if value.tzinfo is None:
        raise Rejected("ends_at", "sharing_needs_timezone")
    if value <= now:
        raise Rejected("ends_at", "sharing_already_past")
    if value > now + timedelta(days=most_days, minutes=5):  # a clock may run a little ahead
        raise Rejected("ends_at", "sharing_too_long")
    return value


def token() -> str:
    return secrets.token_urlsafe(32)


def digest(value: object) -> str | None:
    """The hash a token is found by, or None when this is no token at all."""
    text = str(value or "").strip()
    return hashlib.sha256(text.encode()).hexdigest() if _TOKEN.match(text) else None


def address(base: str, value: str) -> str:
    """The link to send. The token comes after ``#``: a browser keeps that part to itself, so it does not end up in a
    server's log or in the address that a page tells the next one."""
    return f"{base.rstrip('/')}#{value}" if base else ""
