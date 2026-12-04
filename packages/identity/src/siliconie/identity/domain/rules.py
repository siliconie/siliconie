"""Identity's rules, kept apart from where records are stored and how operations are offered."""
from __future__ import annotations

import zoneinfo
from datetime import timedelta

from .errors import Rejected

FIRST, SECOND = "first", "second"
MAX_PASSWORD = 1024
MAX_NAME = 200
TOUCH_EVERY = timedelta(minutes=1)  # how stale last_seen_at may get before a session or key is touched


def assurance_of(methods: list[str]) -> int:
    """How many factors a set of proved methods counts for."""
    return 2 if len(methods) >= 2 else 1


def asks_second_factor(own: list[str], remaining: list[str], needed: int) -> bool:
    """After a first factor, a second is asked for when the person enrolled one of their own (an authenticator
    app, say), or when the interface needs two factors and they have any second factor, a code included."""
    return bool(own) or (needed >= 2 and bool(remaining))


def check_password(password: object, min_length: int, field: str = "password") -> None:
    if not isinstance(password, str) or len(password) < min_length:
        raise Rejected(field, "too_short")
    if len(password) > MAX_PASSWORD:
        raise Rejected(field, "too_long")


def check_display_name(name: str) -> str:
    if len(name) > MAX_NAME:
        raise Rejected("display_name", "too_long")
    return name.strip()


def check_locale(locale: str) -> str:
    if not 2 <= len(locale) <= 20:
        raise Rejected("locale", "invalid")
    return locale


def check_time_zone(name: str) -> str:
    if name not in zoneinfo.available_timezones():
        raise Rejected("time_zone", "invalid")
    return name


def check_name(name: str, field: str = "name") -> str:
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise Rejected(field, "required")
    return name
