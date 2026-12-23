"""Registering for an event. A free seat is confirmed at once; a paid one waits for its payment (seats are held for
half an hour). Once confirmed, each seat gets a pass to show at the door. People can withdraw from a free seat
before it starts; staff can cancel any, refunding it where the checkout can."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id
from siliconie.kernel.isolation import system_context
from siliconie.passes.interface import api as passes

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Registered, Withdrawn
from .ports import as_uuid, checkout, now, store
from .planning import ticket_of

EXPIRE = "events.registration.expire"


def may_see(ev: e.Event, person: UUID | None) -> bool:
    if ev.status == e.DRAFT:
        return False
    return ev.visibility == e.EVERYONE or (person is not None and containers.is_member(person, ev.container_id))


def get(ctx: Context, reg_id: Any, *, lock: bool = False) -> e.Registration:
    key = as_uuid(reg_id, "id")
    r = store().registrations.locked(key) if lock else store().registrations.get(key)
    if r is None or r.container_id != ctx.container.id:
        raise Refused("no_such_registration")
    return r


def _room(ev: e.Event, t: e.TicketType, seats: int) -> None:
    if t.quantity is not None and store().registrations.taken(ev.id, t.id) + seats > t.quantity:
        raise Refused("sold_out")
    if ev.capacity is not None and store().registrations.taken(ev.id) + seats > ev.capacity:
        raise Refused("sold_out")


def register(ctx: Context, ticket_id: Any, seats: Any = 1, *, person: UUID | None, name: str = "",
             pay: dict[str, Any] | None = None, by_staff: bool = False) -> tuple[e.Registration, str]:
    """A registration for ``seats`` of a ticket. Answers it and, for a card, the page to pay on."""
    ev, t = ticket_of(ctx, ticket_id)
    store().events.locked(ev.id)  # one at a time per event, so the last seat is sold once
    if not by_staff:
        if not may_see(ev, person):
            raise Refused("no_such_ticket")
        rules.on_sale(ev, t, now())
    elif ev.status == e.CANCELLED:
        raise Refused("event_cancelled")
    n = rules.count(seats, "seats", high=e.MOST_PER_ORDER) or 1
    if not by_staff:
        if n > t.per_order:
            raise Rejected("seats", "too_many_seats")
        if person is not None and store().registrations.mine(ev.id, person, t.id) + n > t.per_order:
            raise Rejected("seats", "too_many_seats")
    _room(ev, t, n)
    at = now()
    r = e.Registration(id=new_id(), container_id=ev.container_id, event_id=ev.id, ticket_type_id=t.id,
                       person_id=person, name=rules.text(name, "name", 200), seats=n, amount=t.price * n,
                       currency=t.currency, created_at=at)
    if person is None and not r.name:
        raise Rejected("name", "say_who_it_is_for")
    store().registrations.add(r)
    next_url = ""
    if r.amount > 0 and not by_staff:
        how = checkout()
        if how is None:
            raise Refused("paid_tickets_unavailable")
        pay = pay or {}
        account = rules.text(pay.get("account"), "account", 100, needed=True)
        started = how.start(ctx, r.amount, r.currency, account, reference=str(r.id),
                            description=f"{ev.title} - {t.name}"[:100], method=str(pay.get("method") or ""),
                            network=str(pay.get("network") or ""), person=person, payer=pay.get("payer"),
                            return_url=str(pay.get("return_url") or ""))
        r.payment_id = as_uuid(started.get("id"), "payment")
        store().registrations.save(r)
        next_url = str(started.get("next_url") or "")
        if started.get("status") == "succeeded":
            confirm(ctx, r)
        elif started.get("status") == "failed":
            withdraw(ctx, r, note=str(started.get("detail") or "")[:200], refund=False, tell=False)
        else:
            from siliconie.kernel import jobs

            jobs.schedule(EXPIRE, {"id": str(r.id)}, container=r.container_id,
                          at=at + timedelta(minutes=e.HOLD_MINUTES), key=f"events:expire:{r.id}")
    else:
        if by_staff:
            r.note = "added by staff"
        confirm(ctx, r)
    ctx.changed("events.event", resource=ev.id)
    return r, next_url


def confirm(ctx: Context, r: e.Registration) -> e.Registration:
    if r.status != e.PENDING:
        return r
    ev = store().events.get(r.event_id)
    t = store().tickets.get(r.ticket_type_id)
    r.status, r.confirmed_at = e.CONFIRMED, now()
    store().registrations.save(r)
    with system_context(r.container_id) as there:
        for i in range(r.seats):
            passes.issue(there, e.SUBJECT, r.id, person=r.person_id, holder_name=r.name,
                         label=f"{ev.title} - {t.name}" + (f" ({i + 1}/{r.seats})" if r.seats > 1 else ""),
                         valid_until=(ev.ends_at or ev.starts_at) + timedelta(hours=12) if ev.starts_at else None)
        there.emit(Registered(registration=r.id, event=ev.id, container=r.container_id, person=r.person_id,
                              seats=r.seats))
    return r


def withdraw(ctx: Context, r: e.Registration, *, note: str = "", refund: bool = False,
             tell: bool = True) -> e.Registration:
    if r.status == e.WITHDRAWN:
        raise Refused("registration_cancelled")
    was = r.status
    r.status, r.cancelled_at, r.note = e.WITHDRAWN, now(), note[:500]
    with system_context(r.container_id) as there:
        passes.revoke_all(there, e.SUBJECT, r.id, note or "Cancelled")
        if refund and was == e.CONFIRMED and r.amount > 0 and r.payment_id is not None:
            how = checkout()
            if how is not None and how.refund(there, r.payment_id):
                r.note = (r.note + " (refunded)").strip()[:500]
        store().registrations.save(r)
        if tell and was == e.CONFIRMED:
            there.emit(Withdrawn(registration=r.id, event=r.event_id, container=r.container_id, person=r.person_id))
    return r


def leave(ctx: Context, reg_id: Any) -> e.Registration:
    """Someone withdrawing from their own seat: only a free one, before it starts. A paid seat is a matter for the
    organiser, who can refund it."""
    r = get(ctx, reg_id, lock=True)
    if r.person_id != ctx.actor.id:
        raise Refused("no_such_registration")
    ev = store().events.get(r.event_id)
    if r.amount > 0 and r.status == e.CONFIRMED:
        raise Refused("ask_the_organiser")
    if ev.starts_at is not None and ev.starts_at <= now():
        raise Refused("event_started")
    return withdraw(ctx, r, note="withdrew", tell=False)


def paid(ctx: Context, reg_id: UUID) -> None:
    r = store().registrations.locked(reg_id)
    if r is not None and r.status == e.PENDING:
        confirm(ctx, r)
    elif r is not None and r.status == e.WITHDRAWN and r.payment_id is not None:
        r.note = (r.note + " (paid after it lapsed; refund it)").strip()[:500]  # staff see it and refund
        store().registrations.save(r)


def unpaid(ctx: Context, reg_id: UUID, detail: str = "") -> None:
    r = store().registrations.locked(reg_id)
    if r is not None and r.status == e.PENDING:
        withdraw(ctx, r, note=detail or "payment failed", tell=False)


def expire(ctx: Context, reg_id: UUID) -> str:
    """Half an hour on, seats still waiting for their payment go back on sale."""
    r = store().registrations.locked(reg_id)
    if r is None or r.status != e.PENDING:
        return "skipped"
    withdraw(ctx, r, note="payment not confirmed in time", tell=False)
    return "released"


def checked_in(reg_id: UUID, change: int) -> None:
    r = store().registrations.locked(reg_id)
    if r is not None:
        r.checked_in = max(0, min(r.seats, r.checked_in + change))
        store().registrations.save(r)


def summary(ev: e.Event) -> dict[str, Any]:
    regs = store().registrations.of_event(ev.id, (e.CONFIRMED,))
    tickets = store().tickets.of(ev.id)
    out = []
    for t in tickets:
        mine = [r for r in regs if r.ticket_type_id == t.id]
        out.append({"ticket": t.id, "name": t.name, "seats": sum(r.seats for r in mine),
                    "money": str(sum((r.amount for r in mine), Decimal("0")))})
    return {"seats": sum(r.seats for r in regs), "checked_in": sum(r.checked_in for r in regs),
            "pending": store().registrations.taken(ev.id) - sum(r.seats for r in regs), "tickets": out}
