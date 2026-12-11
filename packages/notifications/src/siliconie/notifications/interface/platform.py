"""Sending notifications as platform staff (the ``platform`` audience): to any people, or to a whole place."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, command, query

from siliconie.container.interface import api as containers

from ..application import routing, sending
from ..application.inbox import me
from . import shapes
from .manage import MESSAGE_TYPE

PLATFORM = ["platform"]
SEND = "notifications.platform.send"
PROVIDERS = "notifications.provider.read"
TEST = "notifications.provider.test"
PERMISSIONS = [SEND, PROVIDERS, TEST]


@dataclass
class Send:
    title: str
    body: str = ""
    link: str = ""
    people: list[UUID] = field(default_factory=list)
    place: UUID | None = None  # every active member of this place, as well as ``people``
    channels: list[str] = field(default_factory=lambda: ["push"])
    at: datetime | None = None


@command("notifications.platform.send", permission=SEND, audiences=PLATFORM)
def send(ctx: Context, data: Send) -> dict[str, Any]:
    """Send a notification to people anywhere, and to every member of a place."""
    people = list(data.people)
    if data.place is not None:
        if containers.container_of(data.place) is None:
            raise Invalid(fields={"place": "place_not_found"})
        people += containers.member_ids(data.place)
    if not people:
        raise Invalid(fields={"people": "required"})
    items = sending.notify(ctx, people, MESSAGE_TYPE, data.title, body=data.body, link=data.link,
                           channels=data.channels, at=data.at, container=data.place)
    return {"sent": len(items), "items": [shapes.sent(n) for n in items[:50]]}


@query("notifications.provider.list", permission=PROVIDERS, audiences=PLATFORM)
def providers(ctx: Context) -> dict[str, Any]:
    """Every channel the installed providers serve, each provider, whether it is set up, and the order they are
    tried in (the setting ``notifications.routes``)."""
    return {"items": routing.overview(ctx)}


@dataclass
class Test:
    channel: str
    provider: str


@command("notifications.provider.test", permission=TEST, audiences=PLATFORM)
def test(ctx: Context, data: Test) -> dict[str, str]:
    """Send a test message through one provider to your own address (or your own app installs, for push)."""
    person = me(ctx)
    kind = routing.address_kind(data.channel, [data.provider])
    return routing.test(ctx, data.channel, data.provider, person, sending.addresses_of(person, kind))


OPERATIONS = [send, providers, test]
