"""Sending notifications as platform staff (the ``platform`` audience): to any people, or to a whole place; and
broadcasts, to everyone signed up, to the members of chosen places, or to chosen people. A broadcast is counted
first (how many people, and how many of them have an email address, a phone or the app) and then sent in the
background in parts of at most a thousand people."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Invalid, command, jobs, query

from siliconie.identity.interface import api as identity

from siliconie.container.interface import api as containers

from ..application import routing, sending
from ..application.ports import refusals
from ..domain import rules
from ..domain.entities import EMAIL, PUSH, SMS
from ..application.inbox import me
from . import shapes
from .manage import MESSAGE_TYPE

PLATFORM = ["platform"]
SEND = "notifications.platform.send"
PROVIDERS = "notifications.provider.read"
TEST = "notifications.provider.test"
BROADCAST_PART = "notifications.broadcast.part"
BROADCAST_ADDRESS = "notifications.broadcast.address"
PERMISSIONS = [SEND, PROVIDERS, TEST]
INTERNAL = [BROADCAST_PART, BROADCAST_ADDRESS]
MOST_TYPED = 1_000  # addresses typed by hand, in one broadcast
MOST_PEOPLE = 100_000  # in one broadcast
PART = rules.MAX_RECIPIENTS
COUNTED = 5_000  # past this many people, addresses are not counted one by one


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


@dataclass
class Audience:
    everyone: bool = False  # everyone signed up: every member of the platform's root
    places: list[UUID] = field(default_factory=list)  # the active members of each
    people: list[UUID] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)  # typed by hand: need not belong to anyone here
    phones: list[str] = field(default_factory=list)  # typed by hand; 0712 345 678 takes the calling code


def _typed(ctx: Context, data: Audience) -> tuple[list[str], list[str], list[str]]:
    """The typed email addresses and phone numbers, each written one way and without repeats, and what was typed
    that is neither."""
    code = str(ctx.settings("notifications.calling_code") or "").strip().lstrip("+")
    emails, phones, unusable = [], [], []
    for raw in data.emails:
        found = rules.typed_email(raw)
        (emails.append(found) if found else unusable.append(raw))
    for raw in data.phones:
        found = rules.typed_phone(raw, code)
        (phones.append(found) if found else unusable.append(raw))
    emails, phones = list(dict.fromkeys(emails)), list(dict.fromkeys(phones))
    if len(emails) + len(phones) > MOST_TYPED:
        raise Invalid(fields={"emails": "too_many"})
    return emails, phones, unusable


def _people(data: Audience, *, typed: bool = False) -> list[UUID]:
    found: list[UUID] = []
    if data.everyone:
        root = containers.root()
        if root is not None:
            found += containers.member_ids(root.id, MOST_PEOPLE + 1)
    for place in data.places:
        if containers.container_of(place) is None:
            raise Invalid(fields={"places": "place_not_found"})
        found += containers.member_ids(place, MOST_PEOPLE + 1)
    found += [UUID(str(p)) for p in data.people]
    people = list(dict.fromkeys(found))
    if not people and not typed:
        raise Invalid(fields={"people": "required"})
    if len(people) > MOST_PEOPLE:
        raise Invalid(fields={"people": "too_many"})
    return people


def _reach(people: list[UUID]) -> dict[str, Any]:
    out: dict[str, Any] = {"people": len(people), "counted": len(people) <= COUNTED}
    if out["counted"]:
        out[EMAIL] = sum(1 for p in people if identity.verified_emails(p))
        out[SMS] = sum(1 for p in people if identity.verified_phones(p))
        out[PUSH] = sum(1 for p in people if sending.addresses_of(p, "device"))
    return out


@query("notifications.broadcast.preview", permission=SEND, audiences=PLATFORM)
def broadcast_preview(ctx: Context, data: Audience) -> dict[str, Any]:
    """How many people a broadcast reaches, and how many can get it by email, by text message and in the app;
    and the email addresses and phone numbers typed by hand, with whatever was typed that is neither. Addresses
    are counted only up to five thousand people."""
    emails, phones, unusable = _typed(ctx, data)
    out = _reach(_people(data, typed=bool(emails or phones or unusable)))
    out["typed"] = {EMAIL: len(emails), SMS: len(phones)}
    out["unusable"] = unusable[:50]
    return out


@dataclass
class Broadcast(Audience):
    title: str = ""
    body: str = ""
    link: str = ""
    channels: list[str] = field(default_factory=lambda: ["push"])
    expected: int | None = None  # the number of people the preview showed; refused if it has changed since
    at: datetime | None = None


@command("notifications.broadcast.send", permission=SEND, audiences=PLATFORM)
def broadcast_send(ctx: Context, data: Broadcast) -> dict[str, Any]:
    """Send one message to everyone, to the members of places, or to chosen people, the ways asked for. It goes
    out in the background, in parts of at most a thousand people; each person's own settings still apply."""
    with refusals():
        rules.check_message(data.title, data.body, data.link)
        rules.check_channels(data.channels)
    if not data.channels:
        raise Invalid(fields={"channels": "required"})
    emails, phones, unusable = _typed(ctx, data)
    if unusable:
        raise Invalid(fields={"emails" if any("@" in u for u in unusable) else "phones": "unusable_address"})
    emails = emails if EMAIL in data.channels else []
    phones = phones if SMS in data.channels else []
    people = _people(data, typed=bool(emails or phones))
    if data.expected is not None and data.expected != len(people):
        raise Invalid(fields={"expected": "audience_changed"})
    if data.at is not None and (emails or phones):
        raise Invalid(fields={"at": "not_for_typed_addresses"})
    parts = [people[i:i + PART] for i in range(0, len(people), PART)]
    for part in parts:
        jobs.schedule(BROADCAST_PART, {"people": [str(p) for p in part], "title": data.title, "body": data.body,
                                       "link": data.link, "channels": list(data.channels),
                                       "at": data.at.isoformat() if data.at else None,
                                       "sender": str(ctx.actor.id)},
                      container=ctx.container.id)
    for channel, addresses in ((EMAIL, emails), (SMS, phones)):
        for to in addresses:
            jobs.schedule(BROADCAST_ADDRESS, {"channel": channel, "to": to, "title": data.title, "body": data.body,
                                              "link": data.link}, container=ctx.container.id)
    ctx.changed("broadcast", resource=ctx.container.id)
    return {"people": len(people), "parts": len(parts), "channels": list(data.channels),
            "typed": {EMAIL: len(emails), SMS: len(phones)}}


@dataclass
class BroadcastPart:
    people: list[UUID]
    title: str
    body: str = ""
    link: str = ""
    channels: list[str] = field(default_factory=lambda: ["push"])
    at: datetime | None = None
    sender: UUID | None = None


@command(BROADCAST_PART, permission=BROADCAST_PART, internal=True)
def broadcast_part(ctx: Context, data: BroadcastPart) -> dict[str, int]:
    """Send one part of a broadcast."""
    items = sending.notify(ctx, data.people, MESSAGE_TYPE, data.title, body=data.body, link=data.link,
                           channels=data.channels, at=data.at, sender=data.sender)
    return {"sent": len(items)}


@dataclass
class BroadcastAddress:
    channel: str
    to: str
    title: str
    body: str = ""
    link: str = ""


@command(BROADCAST_ADDRESS, permission=BROADCAST_ADDRESS, internal=True)
def broadcast_address(ctx: Context, data: BroadcastAddress) -> dict[str, str]:
    """Send a broadcast to one address typed by hand."""
    return {"outcome": sending.to_address(ctx, data.channel, data.to, data.title, body=data.body, link=data.link)}


OPERATIONS = [send, providers, test, broadcast_preview, broadcast_send, broadcast_part, broadcast_address]
