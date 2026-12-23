"""Service's rules: names, scopes, and the keys themselves."""
from __future__ import annotations

import re
import secrets
from datetime import timedelta

from .errors import Rejected

KEY_PREFIX = "sk_"  # every service account's API key starts with it
MAX_NAME = 200
MAX_LABEL = 200
MAX_SCOPES = 50
TOUCH_EVERY = timedelta(minutes=5)  # how often a key's last use is written
_SCOPE = re.compile(r"^(\*|[a-z][a-z0-9_]*(\.[a-z0-9_]+)*(\.\*)?)$")


def check_name(name: str, field: str = "name") -> str:
    name = (name or "").strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise Rejected(field, "required")
    return name


def check_scopes(scopes: object) -> tuple[str, ...]:
    """Scopes are permissions, ``area.*`` for every permission under an area, or ``*`` for all (the default)."""
    if scopes is None:
        scopes = ["*"]
    if (not isinstance(scopes, (list, tuple)) or not scopes or len(scopes) > MAX_SCOPES
            or not all(isinstance(s, str) and _SCOPE.match(s) for s in scopes)):
        raise Rejected("scopes", "invalid")
    return tuple(sorted(set(scopes)))


def check_days(days: int, longest: int) -> int:
    if not isinstance(days, int) or not 1 <= days <= longest:
        raise Rejected("days", "out_of_range")
    return days


def in_scope(permission: str, scopes: tuple[str, ...] | list[str]) -> bool:
    for scope in scopes:
        if scope == "*" or scope == permission:
            return True
        if scope.endswith(".*") and permission.startswith(scope[:-1]):
            return True
    return False


TEST_PREFIX = KEY_PREFIX + "test_"  # a key for test payments, so it is told apart at a glance


def new_key(test: bool = False) -> tuple[str, str]:
    """A key and the start of it, shown to tell keys apart. A test key starts ``sk_test_``."""
    start = TEST_PREFIX if test else KEY_PREFIX
    key = start + secrets.token_urlsafe(32)
    return key, key[:len(start) + 7]


def is_test(prefix: str) -> bool:
    return prefix.startswith(TEST_PREFIX)
