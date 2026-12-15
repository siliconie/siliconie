"""Documents' rules: numbers, titles and what a document may hold."""
from __future__ import annotations

import json
import re
from typing import Any

from .errors import Rejected

MAX_DATA = 20_000  # characters of JSON
MAX_FILES = 10
_PREFIX = re.compile(r"^[A-Z0-9]{1,8}$")


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def prefix(value: Any) -> str:
    if not isinstance(value, str) or not _PREFIX.match(value):
        raise Rejected("prefix", "invalid_prefix")
    return value


def number(prefix_: str, year: int, n: int) -> str:
    return f"{prefix_}-{year}-{n:06d}"


def data(value: Any) -> dict[str, Any]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise Rejected("data", "invalid")
    try:
        if len(json.dumps(value, default=str)) > MAX_DATA:
            raise Rejected("data", "too_long")
    except (TypeError, ValueError):
        raise Rejected("data", "invalid") from None
    return value


def files(values: Any) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > MAX_FILES:
        raise Rejected("files", "invalid")
    return list(dict.fromkeys(str(v) for v in values))
