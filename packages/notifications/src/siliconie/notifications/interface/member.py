"""A person's own notifications (the ``member`` audience): the inbox, waiting live for new ones, choices about
how they are reached, and the devices they get phone pushes on. Everyone signed in may use these anywhere;
each answers only about the caller."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import inbox, routing
from . import shapes

MEMBER = ["member"]
OWN = "notifications.own"
PERMISSIONS = [OWN]


@dataclass
class Inbox(Page):
    unread: bool = False


@query("notifications.inbox.list", permission=OWN, audiences=MEMBER)
def listing(ctx: Context, data: Inbox) -> dict[str, Any]:
    """Your notifications, newest first; with ``unread``, only those you have not read."""
    out = page_of(ctx, lambda before, limit: inbox.page(ctx, before, limit, unread=data.unread), data,
                  shapes.notification)
    out["unread"] = inbox.unread(ctx)
    return out


@query("notifications.inbox.count", permission=OWN, audiences=MEMBER)
def count(ctx: Context) -> dict[str, int]:
    """How many of your notifications you have not read."""
    return {"unread": inbox.unread(ctx)}


@dataclass
class Wait:
    since: datetime | None = None
    timeout: int = 25


@query("notifications.inbox.wait", permission=OWN, audiences=MEMBER)
def wait(ctx: Context, data: Wait) -> dict[str, Any]:
    """Wait up to ``timeout`` seconds (25 at most) for notifications that arrive after ``since``, and answer as
    soon as any do. Pass the answer's ``now`` as the next ``since``: calling this in a loop keeps an app live."""
    out = inbox.wait(ctx, data.since, data.timeout)
    return {"items": [shapes.notification(n) for n in out["items"]], "unread": out["unread"], "now": out["now"]}


@dataclass
class Read:
    id: UUID
    read: bool = True


@command("notifications.inbox.read", permission=OWN, audiences=MEMBER)
def read(ctx: Context, data: Read) -> dict[str, Any]:
    """Mark one of your notifications read, or (with ``read`` false) unread again."""
    return shapes.notification(inbox.mark(ctx, data.id, read=data.read))


@command("notifications.inbox.read_all", permission=OWN, audiences=MEMBER)
def read_all(ctx: Context) -> dict[str, int]:
    """Mark every notification of yours read."""
    return {"read": inbox.mark_all(ctx)}


@query("notifications.preference.list", permission=OWN, audiences=MEMBER)
def preferences(ctx: Context) -> dict[str, Any]:
    """Your choices about how notifications reach you. Without a choice, every way the sender asks for is used."""
    return {"items": [shapes.preference(p) for p in inbox.preferences(ctx)],
            "channels": sorted(c for c, names in routing.catalog().items() if names)}


@dataclass
class Prefer:
    channel: str
    enabled: bool
    type: str = "*"  # a type such as "form.response.submitted", a start of one such as "form", or "*" for all


@command("notifications.preference.set", permission=OWN, audiences=MEMBER)
def prefer(ctx: Context, data: Prefer) -> dict[str, Any]:
    """Turn one way of reaching you on or off, for one type of notification, the types that start with a name, or
    all. The most specific choice counts. The inbox always keeps them."""
    return shapes.preference(inbox.prefer(ctx, data.channel, data.type, data.enabled))


@dataclass
class Forget:
    channel: str
    type: str = "*"


@command("notifications.preference.clear", permission=OWN, audiences=MEMBER)
def forget(ctx: Context, data: Forget) -> dict[str, bool]:
    """Remove a choice, so the broader one (or the default) counts again."""
    return {"removed": inbox.forget_preference(ctx, data.channel, data.type)}


@dataclass
class Register:
    token: str
    platform: str  # android, ios or web
    app: str = ""
    device_id: str = ""
    name: str = ""


@command("notifications.device.register", permission=OWN, audiences=MEMBER)
def register(ctx: Context, data: Register) -> dict[str, Any]:
    """Get phone pushes on this app install. Call it at each start: it refreshes the install, and moves it to you
    if someone else had it."""
    return shapes.device(inbox.register(ctx, data.token, data.platform, app=data.app, device_id=data.device_id,
                                        name=data.name))


@dataclass
class Unregister:
    token: str


@command("notifications.device.unregister", permission=OWN, audiences=MEMBER)
def unregister(ctx: Context, data: Unregister) -> dict[str, bool]:
    """Stop phone pushes to this app install, such as when you sign out there."""
    return {"removed": inbox.unregister(ctx, data.token)}


@query("notifications.device.list", permission=OWN, audiences=MEMBER)
def devices(ctx: Context) -> dict[str, Any]:
    """The app installs you get phone pushes on."""
    return {"items": [shapes.device(d) for d in inbox.devices(ctx)]}


OPERATIONS = [listing, count, wait, read, read_all, preferences, prefer, forget, register, unregister, devices]
