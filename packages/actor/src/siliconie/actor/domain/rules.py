"""Actor's rules, kept apart from where records are stored and how operations are offered."""
from __future__ import annotations

import re

from .entities import STATUSES
from .errors import Rejected

MAX_NAME = 200
MAX_SEARCH = 50

_HANDLE = re.compile(r"^[a-z0-9][a-z0-9_.]{1,28}[a-z0-9]$")
_KIND = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
RESERVED_HANDLES = frozenset({
    "admin", "administrator", "api", "help", "me", "moderator", "null", "official", "platform", "root", "security",
    "siliconie", "staff", "support", "system", "www",
})


def check_handle(text: str) -> str:
    """A handle: 3 to 30 letters, digits, dots and underscores, starting and ending with a letter or digit, with
    no two dots together. Handles are compared lower-cased, some are reserved, and one handle names one actor of
    any kind."""
    handle = (text or "").strip().lower().removeprefix("@")
    if not _HANDLE.match(handle) or ".." in handle:
        raise Rejected("handle", "invalid")
    if handle in RESERVED_HANDLES:
        raise Rejected("handle", "reserved")
    return handle


def check_name(name: str, field: str = "display_name", *, required: bool = False) -> str:
    name = (name or "").strip()
    if len(name) > MAX_NAME:
        raise Rejected(field, "too_long")
    if required and not name:
        raise Rejected(field, "required")
    return name


def check_status(status: str) -> str:
    if status not in STATUSES:
        raise Rejected("status", "invalid")
    return status


def check_represents(kind: str, represents: str) -> tuple[str, str]:
    """What an organisation stands for: both a kind (such as ``container``) and an id, or neither."""
    kind, represents = (kind or "").strip(), str(represents or "").strip()
    if not kind and not represents:
        return "", ""
    if not _KIND.match(kind):
        raise Rejected("represents_kind", "invalid")
    if not 1 <= len(represents) <= 64:
        raise Rejected("represents", "invalid")
    return kind, represents


def search_text(text: str) -> str:
    """What to search for: at least two characters, a leading @ dropped."""
    text = (text or "").strip().lower().removeprefix("@")
    if len(text) < 2:
        raise Rejected("text", "too_short")
    if len(text) > MAX_NAME:
        raise Rejected("text", "too_long")
    return text
