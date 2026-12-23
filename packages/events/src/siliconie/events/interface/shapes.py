"""How events are shown in answers."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.passes.interface import api as passes

from ..application import booking
from ..application.ports import store
from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    ids = list(dict.fromkeys(p for p in people if p is not None))
    return {k: a.display_name for k, a in identity.actors(ids).items()} if ids else {}


def ticket(ev: e.Event, t: e.TicketType) -> dict[str, Any]:
    taken = store().registrations.taken(ev.id, t.id)
    left = None if t.quantity is None else max(0, t.quantity - taken)
    if ev.capacity is not None:
        room = max(0, ev.capacity - store().registrations.taken(ev.id))
        left = room if left is None else min(left, room)
    return {"id": t.id, "name": t.name, "price": t.price, "currency": t.currency, "quantity": t.quantity,
            "left": left, "per_order": t.per_order, "sales_start": t.sales_start, "sales_end": t.sales_end,
            "description": t.description, "on_sale": t.on_sale}


def event(ev: e.Event, *, staff: bool = False, person: UUID | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": ev.id, "title": ev.title, "description": ev.description, "kind": ev.kind, "starts_at": ev.starts_at,
        "ends_at": ev.ends_at, "venue": ev.venue, "capacity": ev.capacity, "visibility": ev.visibility,
        "status": ev.status, "reason": ev.reason, "published_at": ev.published_at,
        "tickets": [ticket(ev, t) for t in store().tickets.of(ev.id)],
    }
    mine = [r for r in store().registrations.page(ev.id, None, 50, person=person)] if person else []
    if staff or any(r.status == e.CONFIRMED for r in mine):
        out["online_url"] = ev.online_url
    if staff:
        out["summary"] = booking.summary(ev)
    if person is not None:
        out["registrations"] = registrations(mine, codes=True)
    return out


def events(found: list[e.Event], *, staff: bool = False) -> list[dict[str, Any]]:
    return [{"id": ev.id, "title": ev.title, "kind": ev.kind, "starts_at": ev.starts_at, "ends_at": ev.ends_at,
             "venue": ev.venue, "status": ev.status, "visibility": ev.visibility,
             **({"seats": store().registrations.taken(ev.id)} if staff else {})} for ev in found]


def registrations(found: list[e.Registration], *, codes: bool = False) -> list[dict[str, Any]]:
    who = names(r.person_id for r in found)
    tickets = {}
    for r in found:
        if r.ticket_type_id not in tickets:
            t = store().tickets.get(r.ticket_type_id)
            tickets[r.ticket_type_id] = t.name if t else ""
    out = []
    for r in found:
        row = {"id": r.id, "event": r.event_id, "ticket": r.ticket_type_id, "ticket_name": tickets[r.ticket_type_id],
               "person": r.person_id, "name": who.get(r.person_id) or r.name, "seats": r.seats, "amount": r.amount,
               "currency": r.currency, "status": r.status, "checked_in": r.checked_in, "created_at": r.created_at,
               "confirmed_at": r.confirmed_at, "cancelled_at": r.cancelled_at, "note": r.note}
        if codes:
            row["passes"] = [{"code": p["code"], "status": p["status"]} for p in passes.of_subject(e.SUBJECT, r.id)
                             if p["status"] != "revoked"]
        out.append(row)
    return out
