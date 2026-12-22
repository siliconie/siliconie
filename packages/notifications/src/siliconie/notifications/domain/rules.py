"""Notifications' rules, free of storage and of the framework."""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import datetime

from .entities import (ANY_CHANNEL, DELIVERED, EVERYTHING, FAILED, PLATFORMS, SENT, Device, Dispatch, Notification,
                       Preference)
from .errors import Rejected

_TYPE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_PREFIX = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")
_CHANNEL = re.compile(r"^[a-z][a-z0-9_]{0,19}$")
_APP = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,59}$")
MAX_TYPE, MAX_TITLE, MAX_BODY, MAX_LINK = 100, 200, 4000, 500
MAX_RECIPIENTS = 1000  # in one call
MAX_TOKEN, MAX_NAME, MAX_DEVICES = 4096, 120, 20


def check_type(value: str) -> str:
    value = (value or "").strip()
    if len(value) > MAX_TYPE or not _TYPE.match(value):
        raise Rejected("type", "invalid")
    return value


def check_message(title: str, body: str, link: str) -> tuple[str, str, str]:
    title, body, link = (title or "").strip(), (body or "").strip(), (link or "").strip()
    if not title or len(title) > MAX_TITLE:
        raise Rejected("title", "required" if not title else "too_long")
    if len(body) > MAX_BODY:
        raise Rejected("body", "too_long")
    if len(link) > MAX_LINK or (link and not (link.startswith("/") and not link.startswith("//"))
                                and not link.startswith("https://")):
        raise Rejected("link", "invalid_link")
    return title, body, link


def check_channel(channel: str) -> str:
    """A channel's name. Whether any provider serves it is known only when it is sent."""
    channel = (channel or "").strip()
    if not _CHANNEL.match(channel):
        raise Rejected("channel", "invalid")
    return channel


def check_channels(channels: Iterable[str]) -> list[str]:
    out = list(dict.fromkeys((c or "").strip() for c in channels))
    if len(out) > 10 or any(not _CHANNEL.match(c) for c in out):
        raise Rejected("channels", "invalid")
    return out


def route(serving: Sequence[str], chosen: Sequence[str] | None) -> list[str]:
    """The providers to try for a channel, in order: the ones chosen for it (those still serving it), or, with no
    choice, every provider that serves it in the order they are installed, the ones for any channel last."""
    if chosen:
        return [p for p in dict.fromkeys(chosen) if p in serving]
    return list(serving)


def serves(provider_channel: str, channel: str) -> bool:
    return provider_channel == channel or provider_channel == ANY_CHANNEL


def outcome(dispatches: Iterable[Dispatch]) -> str | None:
    """What a channel's receipts say became of it: delivered when any message arrived, failed when all failed."""
    statuses = {d.status for d in dispatches}
    if DELIVERED in statuses:
        return DELIVERED
    if statuses and statuses <= {FAILED}:
        return FAILED
    if statuses:
        return SENT
    return None


def check_app(app: str) -> str:
    app = (app or "").strip()
    if app and not _APP.match(app):
        raise Rejected("app", "invalid")
    return app


def check_recipients(ids: Sequence[object]) -> None:
    if not ids:
        raise Rejected("to", "required")
    if len(ids) > MAX_RECIPIENTS:
        raise Rejected("to", "too_many")


def check_prefix(value: str) -> str:
    value = (value or "").strip() or EVERYTHING
    if value != EVERYTHING and (len(value) > MAX_TYPE or not _PREFIX.match(value)):
        raise Rejected("type", "invalid")
    return value


def check_device(token: str, platform: str, name: str) -> tuple[str, str]:
    token, name = (token or "").strip(), (name or "").strip()
    if not token or len(token) > MAX_TOKEN:
        raise Rejected("token", "invalid")
    if platform not in PLATFORMS:
        raise Rejected("platform", "invalid")
    if len(name) > MAX_NAME:
        raise Rejected("name", "too_long")
    return token, name


def wanted(preferences: Iterable[Preference], channel: str, type_: str) -> bool:
    """Whether a person wants notifications of this type by this channel: the choice with the longest matching
    type prefix counts; with none, they do."""
    best: Preference | None = None
    for p in preferences:
        if p.channel != channel:
            continue
        matches = p.type_prefix == EVERYTHING or type_ == p.type_prefix or type_.startswith(p.type_prefix + ".")
        if not matches:
            continue
        length = -1 if p.type_prefix == EVERYTHING else len(p.type_prefix)
        if best is None or length > (-1 if best.type_prefix == EVERYTHING else len(best.type_prefix)):
            best = p
    return True if best is None else best.enabled


def push_targets(devices: Iterable[Device], app: str) -> list[Device]:
    """The installs to push one notification to: those that can open it (its app, or any app when it names none;
    an install with no app opens anything), one per phone, the one for its own app first, then the latest seen."""
    able = [d for d in devices if not app or not d.app or d.app == app]
    by_phone: dict[str, Device] = {}
    for d in able:
        key = d.device_id or f"token:{d.token}"
        best = by_phone.get(key)
        if best is None or _rank(d, app) > _rank(best, app):
            by_phone[key] = d
    return sorted(by_phone.values(), key=lambda d: d.token)


def _rank(d: Device, app: str) -> tuple[int, float]:
    exact = 1 if app and d.app == app else 0
    return exact, d.last_seen_at.timestamp() if d.last_seen_at else 0.0


def due(n: Notification, now: datetime) -> bool:
    return not n.released and (n.scheduled_for is None or n.scheduled_for <= now)


_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_PHONE = re.compile(r"^\+[1-9]\d{6,14}$")


def typed_email(raw: str) -> str | None:
    """An email address typed by hand, lower-cased; None when it is not one."""
    value = (raw or "").strip().lower()
    return value if len(value) <= 320 and _EMAIL.match(value) else None


def typed_phone(raw: str, calling_code: str = "") -> str | None:
    """A phone number typed by hand, as +<country><number>. A number without its country (0712 345 678) takes
    ``calling_code``; 255712345678 is read as +255712345678. None when it is not a phone number."""
    value = re.sub(r"[\s\-().]", "", raw or "")
    if value.startswith("00"):
        value = "+" + value[2:]
    elif value.startswith("0") and calling_code.isdigit():
        value = "+" + calling_code + value[1:]
    elif value.isdigit() and len(value) > 9:
        value = "+" + value
    return value if _PHONE.match(value) else None
