"""Rules about templates, free of storage."""
from __future__ import annotations

import json
from typing import Any

from . import entities as e
from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    out = str(value or "").strip()
    if needed and not out:
        raise Rejected(field, "required")
    if len(out) > most:
        raise Rejected(field, "too_long")
    return out


def tags(value: Any) -> list[str]:
    out: list[str] = []
    for t in value or []:
        tag = text(t, "tags", 30, needed=True).lower()
        if tag not in out:
            out.append(tag)
    if len(out) > e.MOST_TAGS:
        raise Rejected("tags", "too_many_tags")
    return out


def payload(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise Rejected("payload", "payload_not_an_object")
    try:
        size = len(json.dumps(value, default=str))
    except (TypeError, ValueError):
        raise Rejected("payload", "payload_not_an_object") from None
    if size > e.MOST_BYTES:
        raise Rejected("payload", "payload_too_large")
    return value
