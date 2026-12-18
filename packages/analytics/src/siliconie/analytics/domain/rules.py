"""Analytics' rules: what a browser may send, how it is cleaned of personal data, and what consent allows.
Ported from the old platform's analytics, which got these right, with subjects, actions and consent added."""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Rejected

SESSION_IDLE = timedelta(minutes=30)
MAX_AGE = timedelta(hours=48)
MAX_FUTURE = timedelta(minutes=10)
MAX_BATCH = 50
MAX_PROPS = 12
RAW_DAYS = 90

COMPONENT_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9][a-z0-9_-]*){1,5}$")
SUBJECT_TYPE_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){0,3}$")
SUBJECT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
PROP_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_NUMBER_RE = re.compile(r"(?<![A-Za-z])\d{3,}(?![A-Za-z])")
_LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{24,}")
_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_PHONE_RE = re.compile(r"\+?\d[\d\s-]{7,}\d")
_BOTS = ("bot", "crawl", "spider", "slurp", "headless", "lighthouse", "preview", "facebookexternalhit", "curl",
         "wget", "python-requests", "httpclient")

# Each browser kind, and the fields it may carry besides route, component, subject and props.
_ALLOWED = {
    e.PAGE_VIEW: set(), e.PAGE_LEAVE: {"value"}, e.IMPRESSION: {"position"}, e.CLICK: {"position", "query"},
    e.SEARCH: {"query", "results"}, e.INTERACTION: set(), e.FORM_START: set(), e.FORM_SUBMIT: set(),
    e.FORM_ABANDON: set(), e.ERROR: set(), e.EXPOSURE: set(), e.VIEW: set(), e.ADD_TO_CART: {"value"},
    e.SHARE: set(),
}
BROWSER_ACCEPTS = tuple(_ALLOWED)


def normalize_route(route: str) -> str:
    """A path's shape, never its values: ids, long numbers and tokens become ``:id``; queries and fragments go."""
    path = (route or "").split("?", 1)[0].split("#", 1)[0].strip()
    if not path.startswith("/"):
        path = "/" + path
    parts = []
    for part in path.split("/")[1:][:8]:
        if not part:
            continue
        if _UUID_RE.fullmatch(part) or _NUMBER_RE.fullmatch(part) or _LONG_TOKEN_RE.fullmatch(part) or "@" in part:
            parts.append(":id")
        else:
            parts.append(part[:40].lower())
    return ("/" + "/".join(parts))[:200]


def scrub(text: str, limit: int = 120) -> str:
    """Text with what could name a person taken out: emails, phone numbers, ids and long tokens."""
    out = _EMAIL_RE.sub("[email]", text or "")
    out = _PHONE_RE.sub("[phone]", out)
    out = _UUID_RE.sub("[id]", out)
    out = _LONG_TOKEN_RE.sub("[token]", out)
    return " ".join(out.split())[:limit]


def normalize_query(query: str) -> str:
    """A search as it is counted: scrubbed, lower case, single spaces."""
    return scrub(query, 80).lower()


def device_of(user_agent: str) -> dict[str, str]:
    """The kind of device, browser and system, never the full user agent."""
    ua = (user_agent or "").lower()
    device = "tablet" if ("ipad" in ua or "tablet" in ua) else "mobile" if ("mobi" in ua or "android" in ua) \
        else "desktop" if ua else ""
    browser = next((name for key, name in (("edg/", "edge"), ("opr/", "opera"), ("samsungbrowser", "samsung"),
                                           ("firefox", "firefox"), ("chrome", "chrome"), ("safari", "safari"))
                    if key in ua), "other" if ua else "")
    system = next((name for key, name in (("android", "android"), ("iphone", "ios"), ("ipad", "ios"),
                                          ("windows", "windows"), ("mac os", "macos"), ("linux", "linux"))
                   if key in ua), "other" if ua else "")
    return {"device": device, "browser": browser, "os": system}


def is_bot(user_agent: str) -> bool:
    ua = (user_agent or "").lower()
    return not ua or any(word in ua for word in _BOTS)


def key_for(secret: bytes, version: int, person: UUID) -> str:
    """A person's pseudonymous key: the same person gives the same key until the version changes, and the key
    cannot be turned back into the person without the platform's secret."""
    return hmac.new(secret, f"{version}:{person}".encode(), hashlib.sha256).hexdigest()[:32]


def allows(level: str, needed: str) -> bool:
    return e.CONSENTS.index(level) >= e.CONSENTS.index(needed)


def check_consent(level: str) -> str:
    if level not in e.CONSENTS:
        raise Rejected("level", "invalid_consent")
    return level


def _props(raw: Any) -> dict[str, Any]:
    if raw in (None, {}):
        return {}
    if not isinstance(raw, dict) or len(raw) > MAX_PROPS:
        raise Rejected("props", "invalid_props")
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not PROP_KEY_RE.fullmatch(key):
            raise Rejected("props", "invalid_props")
        if isinstance(value, bool) or value is None or isinstance(value, (int, float)):
            out[key] = value
        elif isinstance(value, str):
            out[key] = scrub(value, 60)
        else:
            raise Rejected("props", "invalid_props")
    return out


def clean(raw: dict[str, Any], now: datetime) -> dict[str, Any]:
    """One event as a browser sent it, checked and cleaned. Raises Rejected for what it may not send."""
    kind = raw.get("kind")
    if kind not in _ALLOWED:
        raise Rejected("kind", "invalid_event_kind")
    at = raw.get("at") or now
    if isinstance(at, str):
        try:
            at = datetime.fromisoformat(at.replace("Z", "+00:00"))
        except ValueError:
            raise Rejected("at", "invalid_event_time") from None
    if not isinstance(at, datetime) or at.tzinfo is None:
        raise Rejected("at", "invalid_event_time")
    if at < now - MAX_AGE or at > now + MAX_FUTURE:
        raise Rejected("at", "invalid_event_time")
    out: dict[str, Any] = {"kind": kind, "at": at, "route": normalize_route(raw.get("route") or "")}
    component = raw.get("component") or ""
    if not isinstance(component, str) or not isinstance(raw.get("route") or "", str):
        raise Rejected("component", "invalid_event_component")
    if component and not COMPONENT_RE.fullmatch(component):
        raise Rejected("component", "invalid_event_component")
    out["component"] = component
    subject_type, subject_id = raw.get("subject_type") or "", str(raw.get("subject_id") or "")
    if not isinstance(subject_type, str):
        raise Rejected("subject_type", "invalid_subject")
    if bool(subject_type) != bool(subject_id):
        raise Rejected("subject_type", "invalid_subject")
    if subject_type and (not SUBJECT_TYPE_RE.fullmatch(subject_type) or not SUBJECT_ID_RE.fullmatch(subject_id)):
        raise Rejected("subject_type", "invalid_subject")
    out["subject_type"], out["subject_id"] = subject_type, subject_id
    allowed = _ALLOWED[kind]
    for name in ("query", "results", "position", "value"):
        if raw.get(name) not in (None, "") and name not in allowed:
            raise Rejected(name, "not_for_this_event")
    if raw.get("query") and not isinstance(raw["query"], str):
        raise Rejected("query", "invalid_query")
    if raw.get("query"):
        out["query"] = normalize_query(raw["query"])
    if kind == e.SEARCH and not out.get("query"):
        raise Rejected("query", "invalid_query")
    for name in ("results", "position"):
        value = raw.get(name)
        if value is not None:
            if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 100000:
                raise Rejected(name, "invalid_event_number")
            out[name] = value
    if raw.get("value") is not None:
        if isinstance(raw["value"], bool):
            raise Rejected("value", "invalid_event_number")
        try:
            out["value"] = Decimal(str(raw["value"]))
        except InvalidOperation:
            raise Rejected("value", "invalid_event_number") from None
        if not out["value"].is_finite() or abs(out["value"]) > Decimal("1e12"):
            raise Rejected("value", "invalid_event_number")
    if kind == e.ERROR:
        out["component"] = out["component"] or "app.error"
    out["props"] = _props(raw.get("props"))
    return out


def weight(kind: str) -> float:
    return e.WEIGHTS.get(kind, 0.0)
