"""Going to events (``member``): see what's on here, register (paying where a ticket has a price), see your passes
and withdraw from a free seat."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, Page, command, page_of, query

from ..application import booking
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain.errors import Refused
from . import shapes

MEMBER = ["member"]
ATTEND = "events.attend"
PERMISSIONS = [ATTEND]


@query("events.place.list", permission=ATTEND, audiences=MEMBER)
def place_list(ctx: Context, data: Page) -> dict[str, Any]:
    """What's on here and still to come: events for members, if you are one, and events open to everyone."""
    member = containers.is_member(ctx.actor.id, ctx.container.id)
    out = page_of(ctx, lambda after, limit: store().events.page(
        ctx.container.id, after, limit, statuses=[e.PUBLISHED], upcoming=True,
        visibilities=[] if member else [e.EVERYONE]), data, lambda ev: ev)
    return {**out, "items": shapes.events(out["items"])}


@dataclass
class One:
    id: UUID


def _visible(ctx: Context, event_id: Any) -> e.Event:
    ev = store().events.get(event_id)
    if ev is None or ev.container_id != ctx.container.id or not booking.may_see(ev, ctx.actor.id):
        raise Refused("no_such_event")
    return ev


@query("events.place.show", permission=ATTEND, audiences=MEMBER)
def place_show(ctx: Context, data: One) -> dict[str, Any]:
    """An event, its tickets and seats left, and your registrations with their pass codes. The online link shows
    once you hold a seat."""
    with refusals():
        return shapes.event(_visible(ctx, data.id), person=ctx.actor.id)


@dataclass
class Register:
    ticket: UUID
    seats: int = 1
    account: str = ""  # for a priced ticket: the phone that pays, or for a card your email
    method: str = ""  # mobile_money (the default) or card
    network: str = ""
    payer: dict[str, str] = field(default_factory=dict)
    return_url: str = ""


@command("events.event.register", permission=ATTEND, audiences=MEMBER)
def event_register(ctx: Context, data: Register) -> dict[str, Any]:
    """Take seats. A free one is confirmed at once with a pass per seat; a priced one waits for the payment (seats
    are held for 30 minutes), and for a card, ``next_url`` is the page to pay on."""
    with refusals():
        r, next_url = booking.register(ctx, data.ticket, data.seats, person=ctx.actor.id,
                                       pay={"account": data.account, "method": data.method, "network": data.network,
                                            "payer": data.payer or None, "return_url": data.return_url})
    return {**shapes.registrations([r], codes=True)[0], "next_url": next_url}


@query("events.mine.list", permission=ATTEND, audiences=MEMBER)
def mine_list(ctx: Context, data: Page) -> dict[str, Any]:
    """Your registrations here, newest first, with pass codes."""
    out = page_of(ctx, lambda after, limit: [r for r in store().registrations.of_person(ctx.container.id,
                                                                                      ctx.actor.id)
                                             if after is None or str(r.id) < after][:limit], data, lambda r: r)
    return {**out, "items": shapes.registrations(out["items"], codes=True)}


@command("events.registration.leave", permission=ATTEND, audiences=MEMBER)
def registration_leave(ctx: Context, data: One) -> dict[str, Any]:
    """Give up your free seats before the event starts. For a paid seat, ask the organiser."""
    with refusals():
        return shapes.registrations([booking.leave(ctx, data.id)])[0]


OPERATIONS = [place_list, place_show, event_register, mine_list, registration_leave]
