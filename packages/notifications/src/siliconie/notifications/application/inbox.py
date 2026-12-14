"""A person's own side: their inbox, live waiting for new notifications, their choices about how to be reached,
and the devices they get phone pushes on. Every use case acts on the signed-in person."""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Forbidden, NotFound, new_id, push

from ..domain import rules
from ..domain.entities import Device, Notification, Preference
from ..domain.errors import Rejected
from .ports import now, refusals, store

WAIT_STEP = 1.0  # seconds between looks while waiting
MAX_WAIT = 25  # seconds; under the usual 30-second proxy timeout


def me(ctx: Context) -> UUID:
    if not ctx.actor.is_a("person"):
        raise Forbidden(code="person_required")
    return ctx.actor.id


def _mine(ctx: Context, notification_id: UUID) -> Notification:
    n = store().notifications.get(notification_id)
    if n is None or n.recipient_id != me(ctx) or not n.released:
        raise NotFound(code="notification_not_found")
    return n


def page(ctx: Context, before: str | None, limit: int, *, unread: bool = False) -> list[Notification]:
    return store().notifications.inbox(me(ctx), before, limit, unread=unread)


def unread(ctx: Context) -> int:
    return store().notifications.unread(me(ctx))


def mark(ctx: Context, notification_id: UUID, *, read: bool = True) -> Notification:
    n = _mine(ctx, notification_id)
    n.read_at = (n.read_at or now()) if read else None
    store().notifications.save(n)
    ctx.changed("inbox", resource=n.recipient_id)
    _read(n.recipient_id)
    return n


def mark_all(ctx: Context) -> int:
    person = me(ctx)
    count = store().notifications.read_all(person, now())
    ctx.changed("inbox", resource=person)
    _read(person)
    return count


def _read(person: UUID) -> None:
    """The person's other screens show the new count at once."""
    push([person], "notifications.read", {"unread": store().notifications.unread(person)})


def wait(ctx: Context, since: datetime | None, timeout: int) -> dict[str, Any]:
    """What reached the inbox after ``since``, waiting up to ``timeout`` seconds for something to come. Answers
    ``now`` to pass back as ``since`` next time."""
    person = me(ctx)
    timeout = max(0, min(int(timeout), MAX_WAIT))
    started = now()
    since = since or started
    deadline = time.monotonic() + timeout
    while True:
        found = store().notifications.released_since(person, since, 50)
        if found or time.monotonic() >= deadline:
            break
        time.sleep(WAIT_STEP)
    latest = max((n.released_at for n in found), default=None)
    return {"items": found, "unread": store().notifications.unread(person),
            "now": max(latest, started) if latest else started}


# Preferences ------------------------------------------------------------------------------------------------------

def preferences(ctx: Context) -> list[Preference]:
    return store().preferences.of_person(me(ctx))


def prefer(ctx: Context, channel: str, type_prefix: str, enabled: bool) -> Preference:
    person = me(ctx)
    with refusals():
        channel = rules.check_channel(channel)
        type_prefix = rules.check_prefix(type_prefix)
    return store().preferences.put(Preference(id=new_id(), person_id=person, channel=channel,
                                              type_prefix=type_prefix, enabled=enabled, changed_at=now()))


def forget_preference(ctx: Context, channel: str, type_prefix: str) -> bool:
    with refusals():
        type_prefix = rules.check_prefix(type_prefix)
    return store().preferences.remove(me(ctx), channel, type_prefix)


# Devices ----------------------------------------------------------------------------------------------------------

def register(ctx: Context, token: str, platform: str, *, app: str = "", device_id: str = "",
             name: str = "") -> Device:
    person = me(ctx)
    with refusals():
        token, name = rules.check_device(token, platform, name)
        app = rules.check_app(app)
        if len(device_id) > 200:
            raise Rejected("device_id", "too_long")
        if len(store().devices.of_person(person)) >= rules.MAX_DEVICES and not any(
                d.token == token for d in store().devices.of_person(person)):
            raise Rejected("token", "too_many")
    at = now()
    return store().devices.put(Device(id=new_id(), person_id=person, token=token, platform=platform, app=app,
                                      device_id=device_id.strip(), name=name, last_seen_at=at, created_at=at))


def unregister(ctx: Context, token: str) -> bool:
    return store().devices.remove(me(ctx), token)


def devices(ctx: Context) -> list[Device]:
    return store().devices.of_person(me(ctx))
