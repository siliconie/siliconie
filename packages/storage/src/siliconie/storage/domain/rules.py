"""Storage's rules: clean names and types, size limits, where bytes are kept, and what may be shown inline."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from fnmatch import fnmatchcase
from uuid import UUID

from .errors import Rejected

MAX_NAME = 200
TYPE = re.compile(r"^[a-z0-9][a-z0-9!#$&^_.+-]{0,63}/[a-z0-9][a-z0-9!#$&^_.+-]{0,126}$")
PURPOSE = re.compile(r"^([a-z][a-z0-9_]{0,39}(\.[a-z][a-z0-9_]{0,39}){0,3})?$")
UNKNOWN = "application/octet-stream"

# Types a browser shows without running anything: only these open in the browser rather than download.
INLINE = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/avif", "application/pdf", "text/plain"}
INLINE_FAMILIES = ("audio/", "video/")


def clean_name(name: str) -> str:
    """A file's own name: no folders, no control characters, at most 200 characters."""
    value = unicodedata.normalize("NFC", str(name or "")).replace("\\", "/").rsplit("/", 1)[-1]
    value = " ".join("".join(ch for ch in value if unicodedata.category(ch)[0] != "C").split())
    if value in ("", ".", ".."):
        raise Rejected("name", "invalid_file_name")
    if len(value) > MAX_NAME:
        raise Rejected("name", "too_long")
    return value


def clean_type(content_type: str) -> str:
    """A media type such as ``image/png``, without parameters; unknown when empty."""
    value = str(content_type or "").split(";", 1)[0].strip().lower()
    if not value:
        return UNKNOWN
    if not TYPE.match(value):
        raise Rejected("content_type", "invalid_type")
    return value


def check_type(content_type: str, allowed: list[str]) -> None:
    """``allowed`` holds types and families such as ``image/*``; empty allows any."""
    if allowed and not any(fnmatchcase(content_type, str(a).strip().lower()) for a in allowed):
        raise Rejected("content_type", "type_not_allowed")


def check_size(size: int, limit: int) -> None:
    if size < 1:
        raise Rejected("size", "empty")
    if size > limit:
        raise Rejected("size", "too_large")


def check_purpose(purpose: str) -> str:
    if not PURPOSE.match(purpose or ""):
        raise Rejected("purpose", "invalid_purpose")
    return purpose or ""


def key_for(container_id: UUID, file_id: UUID, at: datetime) -> str:
    """Where a provider keeps a file's bytes: by place and month, never by the name people gave it."""
    return f"{container_id}/{at:%Y/%m}/{file_id}"


def inline(content_type: str) -> bool:
    return content_type in INLINE or content_type.startswith(INLINE_FAMILIES)


def route(serving: list[str], chosen: list[str] | None) -> list[str]:
    """The providers to try for new files, in order: the chosen ones that are installed, else every one."""
    if not chosen:
        return list(serving)
    return [name for name in chosen if name in serving]


def purpose_limits(overrides: object, purpose: str) -> tuple[float | None, list[str] | None]:
    """A place's own limits for a purpose, from the ``storage.purposes`` setting: ``{"thread.voice": {"max_size":
    10, "types": ["audio/*"]}}``, sizes in megabytes. The longest matching name wins, so ``thread`` covers every
    thread purpose without its own entry. Answers (megabytes, types), each None when not set."""
    if not isinstance(overrides, dict) or not purpose:
        return None, None
    parts = purpose.split(".")
    for n in range(len(parts), 0, -1):
        entry = overrides.get(".".join(parts[:n]))
        if isinstance(entry, dict):
            size = entry.get("max_size")
            types = entry.get("types")
            return (float(size) if isinstance(size, (int, float)) and not isinstance(size, bool) and size > 0
                    else None,
                    [str(t) for t in types] if isinstance(types, list) else None)
    return None, None
