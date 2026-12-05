"""The rules of the HTTP protocol, with no web framework in sight.

    POST /api/v1/{audience}/{operation}
    Content-Type: application/json
    Siliconie-Container: <container id>        optional when the deployment names a default
    Idempotency-Key: <key>                     optional, for commands
    Accept-Language: sw, en;q=0.8              optional
    Authorization: Bearer <token> | Key <key>  for programs
    Siliconie-Session: cookie                  for browsers: the session lives in an httpOnly cookie
    Siliconie-CSRF: <value of the csrf cookie> required whenever the session cookie is used

Every answer is JSON: ``{"data": ..., "request_id": ...}`` or ``{"error": {"code", "status", "message", ...}}``.
"""
from __future__ import annotations

import hmac
import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

CONTAINER_HEADER = "siliconie-container"
SESSION_MODE_HEADER = "siliconie-session"
CSRF_HEADER = "siliconie-csrf"
IDEMPOTENCY_HEADER = "idempotency-key"
REPLAYED_HEADER = "Siliconie-Replayed"

SESSION_COOKIE = "siliconie_session"
CSRF_COOKIE = "siliconie_csrf"

IDEMPOTENCY_KEY_LENGTH = 200
OPERATION = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
AUDIENCE = re.compile(r"^[a-z][a-z0-9_]*$")
JSON_TYPES = ("application/json",)


@dataclass(frozen=True)
class Call:
    """One HTTP call, as the web framework received it. Header and cookie names are lower case."""

    audience: str
    operation: str
    method: str = "POST"
    content_type: str = "application/json"
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=dict)
    cookies: Mapping[str, str] = field(default_factory=dict)
    address: str = ""

    def header(self, name: str) -> str:
        return self.headers.get(name.lower(), "").strip()

    @property
    def wants_cookie(self) -> bool:
        return self.header(SESSION_MODE_HEADER).lower() == "cookie"


@dataclass(frozen=True)
class Cookie:
    name: str
    value: str
    http_only: bool = True


@dataclass
class Answer:
    """What to send back: a status, a JSON body, and cookies to set or clear."""

    status: int
    body: dict[str, Any]
    headers: dict[str, str] = field(default_factory=dict)
    set_cookies: list[Cookie] = field(default_factory=list)
    clear_cookies: list[str] = field(default_factory=list)


def well_formed(audience: str, operation: str) -> bool:
    return bool(AUDIENCE.match(audience) and OPERATION.match(operation))


def same_secret(a: str, b: str) -> bool:
    """Compare two secrets in constant time; an empty one never matches."""
    return bool(a) and bool(b) and hmac.compare_digest(a.encode(), b.encode())


def language(header: str, offered: Sequence[str], default: str) -> str:
    """The best of ``offered`` for an ``Accept-Language`` header: by weight, then by order; a regional tag
    such as ``sw-TZ`` matches ``sw``."""
    choices = []
    for position, part in enumerate(header.split(",")):
        tag, _, params = part.strip().partition(";")
        tag = tag.strip().lower()
        if not tag:
            continue
        weight = 1.0
        params = params.strip()
        if params.startswith("q="):
            try:
                weight = float(params[2:])
            except ValueError:
                continue
        if weight > 0:
            choices.append((-weight, position, tag))
    for _, _, tag in sorted(choices):
        for candidate in (tag, tag.split("-")[0]):
            if candidate in offered:
                return candidate
    return default
