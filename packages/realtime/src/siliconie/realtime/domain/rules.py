"""What goes over a live connection: each person listens on a group of their own, and every push is a small
envelope of a kind and its data."""
from __future__ import annotations

import json
import re
from typing import Any, Mapping
from uuid import UUID

KIND = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")  # such as thread.message or notifications.new
MAX_BYTES = 16 * 1024  # a push says what changed; the app reads the rest through operations


class Unpushable(ValueError):
    """A push that must not be sent: a bad kind, data that is not JSON, or too much of it."""


def group_of(person: UUID) -> str:
    """The group a person's connections listen on. Channels allows letters, digits, hyphens and dots."""
    return f"person.{person.hex}"


def envelope(kind: str, data: Mapping[str, Any]) -> dict[str, Any]:
    if not KIND.match(kind):
        raise Unpushable(f"{kind!r} is not a push kind")
    body = {"kind": kind, "data": dict(data)}
    try:
        size = len(json.dumps(body, default=str).encode())
    except (TypeError, ValueError) as exc:
        raise Unpushable(str(exc)) from None
    if size > MAX_BYTES:
        raise Unpushable(f"{kind} is {size} bytes; push what changed, not the thing itself")
    return json.loads(json.dumps(body, default=str))
