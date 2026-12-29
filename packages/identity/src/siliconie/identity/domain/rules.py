"""Identity's rules, kept apart from where records are stored and how operations are offered."""
from __future__ import annotations

import re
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


def asks_second_factor(own: list[str], remaining: list[str], needed: int, wants: bool | None = None) -> bool:
    """After a first factor, is a second asked for? Always when the interface needs two factors and the person
    has any second factor, a code included. Otherwise it is the person's choice (``wants``); with no choice made,
    when they enrolled one of their own (an authenticator app, say)."""
    if needed >= 2:
        return bool(remaining)
    if wants is None:
        return bool(own)
    return wants and bool(remaining)


# A person's own security choices, within what the platform allows.
LOCK_CHOICES = ("now", "5m", "30m", "never")  # when an app locks after it is left; the app keeps it
STAY_CHOICES = {"1d": 86400, "7d": 7 * 86400, "30d": 30 * 86400}  # how long a sign-in lasts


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


_HANDLE = re.compile(r"^[a-z0-9][a-z0-9_.]{1,28}[a-z0-9]$")
_KIND = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
RESERVED_HANDLES = frozenset({
    "admin", "administrator", "api", "help", "me", "moderator", "null", "official", "platform", "root", "security",
    "siliconie", "staff", "support", "system", "www",
})


def check_handle(text: str) -> str:
    """A handle: 3 to 30 letters, digits, dots and underscores, starting and ending with a letter or digit, with
    no two dots together. Handles are compared lower-cased, and some are reserved."""
    handle = (text or "").strip().lower().removeprefix("@")
    if not _HANDLE.match(handle) or ".." in handle:
        raise Rejected("handle", "invalid")
    if handle in RESERVED_HANDLES:
        raise Rejected("handle", "reserved")
    return handle


def check_kind(kind: str) -> str:
    if not _KIND.match(kind or ""):
        raise Rejected("kind", "invalid")
    return kind


_SCOPE = re.compile(r"^(\*|[a-z][a-z0-9_]*(\.[a-z0-9_]+)*(\.\*)?)$")
MAX_SCOPES = 50

# What a token may never do, whatever its scopes: change how its person signs in, close the account, mint more
# tokens, or raise a session. These need the person, signed in.
NEVER_WITH_A_TOKEN = frozenset({"identity.me.factors", "identity.me.close", "identity.me.tokens",
                                "identity.session.step_up"})


def check_scopes(scopes: object, *, required: bool) -> tuple[str, ...]:
    """Scopes are permissions, ``area.*`` for every permission under an area, or ``*`` for all."""
    if scopes is None:
        scopes = [] if required else ["*"]
    if (not isinstance(scopes, (list, tuple)) or len(scopes) > MAX_SCOPES
            or not all(isinstance(s, str) and _SCOPE.match(s) for s in scopes)):
        raise Rejected("scopes", "invalid")
    if required and not scopes:
        raise Rejected("scopes", "required")
    return tuple(sorted(set(scopes)))


def in_scope(permission: str, scopes: tuple[str, ...] | list[str]) -> bool:
    for scope in scopes:
        if scope == "*" or scope == permission:
            return True
        if scope.endswith(".*") and permission.startswith(scope[:-1]):
            return True
    return False


def check_name(name: str, field: str = "name") -> str:
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise Rejected(field, "required")
    return name
