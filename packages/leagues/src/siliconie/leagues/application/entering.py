"""Entering a league: members enter (paying where it costs), staff add or remove entrants, and paid entries wait for
their payment."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, jobs, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import Entered
from .ports import as_uuid, checkout, now, store
from .running import league

EXPIRE = "leagues.entry.expire"


def open_to(ctx: Context, key: UUID) -> e.League:
    lg = store().leagues.get(key)
    if lg is None or lg.container_id != ctx.container.id or lg.status == e.DRAFT:
        raise Refused("no_such_league")
    if not containers.is_member(ctx.actor.id, lg.container_id, through_ancestors=True):
        raise Refused("no_such_league")
    return lg


def _name(person: UUID, given: Any) -> str:
    name = rules.text(given, "name", 80)
    if name:
        return name
    found = identity.actors([person])
    return found[person].display_name[:80] if person in found else ""


def _room(lg: e.League) -> None:
    if lg.max_entrants and store().entries.taken(lg.id) >= lg.max_entrants:
        raise Refused("league_full")


def _confirm(ctx: Context, x: e.Entry) -> None:
    x.status = e.CONFIRMED
    store().entries.save(x)
    ctx.emit(Entered(entry=x.id, league=x.league_id, container=x.container_id, person=x.person_id))


def enter(ctx: Context, key: UUID, name: Any = None, pay: dict[str, Any] | None = None) -> tuple[e.Entry, str]:
    """Enter a league before it starts. A paid entry waits for its payment, half an hour at most."""
    lg = open_to(ctx, key)
    lg = store().leagues.locked(lg.id)
    if lg.status != e.OPEN:
        raise Refused("league_not_open")
    if lg.starts_at is not None and now() >= lg.starts_at:
        raise Refused("entries_closed")
    found = store().entries.find(lg.id, ctx.actor.id)
    if found is not None and found.status != e.WITHDRAWN:
        return found, ""
    _room(lg)
    x = found or e.Entry(id=new_id(), league_id=lg.id, container_id=lg.container_id, person_id=ctx.actor.id)
    x.name, x.amount, x.status, x.joined_at, x.note, x.payment_id = (_name(ctx.actor.id, name), lg.fee, e.PENDING,
                                                                     now(), "", None)
    (store().entries.save if found else store().entries.add)(x)
    next_url = ""
    if x.amount > 0:
        how = checkout()
        if how is None:
            raise Refused("paid_entry_unavailable")
        pay = pay or {}
        account = rules.text(pay.get("account"), "account", 100, needed=True)
        started = how.start(ctx, x.amount, lg.currency, account, reference=str(x.id),
                            description=f"{lg.title} - entry"[:100], method=str(pay.get("method") or ""),
                            network=str(pay.get("network") or ""), person=ctx.actor.id, payer=pay.get("payer"),
                            return_url=str(pay.get("return_url") or ""))
        x.payment_id = as_uuid(started.get("id"), "payment")
        store().entries.save(x)
        next_url = str(started.get("next_url") or "")
        if started.get("status") == "succeeded":
            _confirm(ctx, x)
        elif started.get("status") == "failed":
            x.status, x.note = e.WITHDRAWN, str(started.get("detail") or "payment failed")[:200]
            store().entries.save(x)
        else:
            jobs.schedule(EXPIRE, {"id": str(x.id)}, container=x.container_id,
                          at=now() + timedelta(minutes=e.HOLD_MINUTES), key=f"leagues:expire:{x.id}")
    else:
        _confirm(ctx, x)
    ctx.changed("leagues.league", resource=lg.id)
    return x, next_url


def leave(ctx: Context, key: UUID) -> e.Entry:
    """Leave a free league before it starts. A paid entry is a matter for the organiser, who can refund it."""
    lg = open_to(ctx, key)
    x = store().entries.find(lg.id, ctx.actor.id)
    if x is None or x.status == e.WITHDRAWN:
        raise Refused("no_such_league_entry")
    if x.amount > 0 and x.status == e.CONFIRMED:
        raise Refused("ask_the_league_organiser")
    if lg.starts_at is not None and now() >= lg.starts_at:
        raise Refused("league_started")
    x.status, x.note = e.WITHDRAWN, "left"
    store().entries.save(x)
    ctx.changed("leagues.league", resource=lg.id)
    return x


def add(ctx: Context, key: UUID, person: Any, name: Any = None) -> e.Entry:
    """Staff add an entrant, free of charge: a member of the place."""
    lg = league(ctx, key, lock=True)
    if lg.status in (e.SETTLED, e.CANCELLED):
        raise Refused("league_is_over")
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, lg.container_id, through_ancestors=True):
        raise Refused("no_such_league_member")
    found = store().entries.find(lg.id, who)
    if found is not None and found.status != e.WITHDRAWN:
        return found
    _room(lg)
    x = found or e.Entry(id=new_id(), league_id=lg.id, container_id=lg.container_id, person_id=who)
    x.name, x.amount, x.joined_at, x.note, x.payment_id = _name(who, name), Decimal("0"), now(), "added by staff", None
    (store().entries.save if found else store().entries.add)(x)
    _confirm(ctx, x)
    ctx.changed("leagues.league", resource=lg.id)
    return x


def withdraw(ctx: Context, key: UUID, *, refund: bool = True) -> e.Entry:
    """Staff take an entrant out; a paid entry is refunded where payments can."""
    x = store().entries.locked(key)
    if x is None or x.container_id != ctx.container.id or x.status == e.WITHDRAWN:
        raise Refused("no_such_league_entry")
    was = x.status
    x.status, x.note = e.WITHDRAWN, "removed by staff"
    if refund and was == e.CONFIRMED and x.amount > 0 and x.payment_id is not None:
        how = checkout()
        if how is not None and how.refund(ctx, x.payment_id):
            x.note += " (refunded)"
    store().entries.save(x)
    ctx.changed("leagues.league", resource=x.league_id)
    return x


def paid(ctx: Context, key: UUID) -> None:
    x = store().entries.locked(key)
    if x is None:
        return
    if x.status == e.PENDING:
        with system_context(x.container_id) as there:
            _confirm(there, x)
    elif x.status == e.WITHDRAWN:
        x.note = (x.note + " (paid after it lapsed; refund it)").strip()[:500]
        store().entries.save(x)


def unpaid(ctx: Context, key: UUID, detail: str = "") -> None:
    x = store().entries.locked(key)
    if x is not None and x.status == e.PENDING:
        x.status, x.note = e.WITHDRAWN, (detail or "payment failed")[:200]
        store().entries.save(x)


def expire(ctx: Context, key: UUID) -> str:
    x = store().entries.locked(key)
    if x is None or x.status != e.PENDING:
        return "skipped"
    x.status, x.note = e.WITHDRAWN, "payment not confirmed in time"
    store().entries.save(x)
    return "released"
