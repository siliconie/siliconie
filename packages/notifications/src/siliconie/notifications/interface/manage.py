"""Sending notifications to a place's members (the ``manage`` audience), and the internal operations jobs run."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, command

from siliconie.container.interface import api as containers

from ..application import sending
from . import shapes

MANAGE = ["manage"]
SEND = "notifications.send"
PERMISSIONS = [SEND]
MESSAGE_TYPE = "notifications.message"  # what people send by hand, to tell it from what packages send


@dataclass
class Send:
    title: str
    body: str = ""
    link: str = ""
    to: list[UUID] = field(default_factory=list)  # members of this place; empty with ``everyone``
    everyone: bool = False  # every active member of this place
    channels: list[str] = field(default_factory=lambda: ["push"])  # any channel a provider serves: push, email…
    at: datetime | None = None  # later; now when empty


def recipients(container_id: UUID, to: list[UUID], everyone: bool) -> list[UUID]:
    if everyone:
        return containers.member_ids(container_id)
    strangers = [p for p in to if not containers.is_member(p, container_id)]
    if strangers:
        raise Invalid(fields={"to": "not_member"})
    return list(to)


@command("notifications.send", permission=SEND, audiences=MANAGE)
def send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send a notification to some members of this place, or to all of them."""
    people = recipients(ctx.container.id, data.to, data.everyone)
    if not people:
        raise Invalid(fields={"to": "required"})
    items = sending.notify(ctx, people, MESSAGE_TYPE, data.title, body=data.body, link=data.link,
                           channels=data.channels, at=data.at)
    return {"sent": len(items), "items": [shapes.sent(n) for n in items[:50]]}


@dataclass
class Release:
    ids: list[UUID]


@command("notifications.release", permission="notifications.release", internal=True)
def release(ctx: Context, data: Release) -> dict[str, int]:
    """Put scheduled notifications in their inboxes once their time has come."""
    return {"released": sending.release_ids(ctx, data.ids)}


@dataclass
class Deliver:
    id: UUID
    channel: str


@command("notifications.deliver", permission="notifications.deliver", internal=True)
def deliver(ctx: Context, data: Deliver) -> dict[str, str]:
    """Send one notification one way."""
    return {"outcome": sending.deliver(ctx, data.id, data.channel)}


OPERATIONS = [send, release, deliver]
INTERNAL = ["notifications.release", "notifications.deliver"]
