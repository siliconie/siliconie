"""Planning an event: draft it with its tickets, publish it, change it (people holding seats hear of a new time or
place), and call it off (seats are cancelled, passes revoked and paid seats refunded where the checkout can)."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Cancelled, Moved, Starting
from .ports import as_uuid, now, store

REMIND = "events.event.remind"


def get(ctx: Context, event_id: Any, *, lock: bool = False) -> e.Event:
    key = as_uuid(event_id, "id")
    ev = store().events.locked(key) if lock else store().events.get(key)
    if ev is None or ev.container_id != ctx.container.id:
        raise Refused("no_such_event")
    return ev


def _apply(ev: e.Event, given: dict[str, Any]) -> bool:
    """Sets what was given; says whether its time or place changed."""
    before = (ev.starts_at, ev.ends_at, ev.venue, ev.online_url)
    if "title" in given:
        ev.title = rules.text(given["title"], "title", 200, needed=True)
    if "description" in given:
        ev.description = rules.text(given["description"], "description", 10000)
    if "kind" in given:
        ev.kind = rules.text(given["kind"], "kind", 40)
    if "venue" in given:
        ev.venue = rules.text(given["venue"], "venue", 300)
    if "online_url" in given:
        ev.online_url = rules.url(given["online_url"])
    for k in ("starts_at", "ends_at"):
        if k in given:
            setattr(ev, k, rules.when(given[k], k))
    if "capacity" in given:
        ev.capacity = rules.count(given["capacity"], "capacity")
    if given.get("visibility") is not None:
        if given["visibility"] not in e.VISIBILITIES:
            raise Rejected("visibility", "invalid_event_visibility")
        ev.visibility = given["visibility"]
    if ev.starts_at and ev.ends_at and ev.ends_at < ev.starts_at:
        raise Rejected("ends_at", "ends_before_it_starts")
    return before != (ev.starts_at, ev.ends_at, ev.venue, ev.online_url)


def create(ctx: Context, given: dict[str, Any]) -> e.Event:
    ev = e.Event(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=now())
    _apply(ev, given)
    if not ev.title:
        raise Rejected("title", "required")
    store().events.add(ev)
    for t in given.get("tickets") or []:
        add_ticket(ctx, ev.id, t)
    ctx.changed("events.event", resource=ev.id)
    return ev


def update(ctx: Context, event_id: Any, given: dict[str, Any]) -> e.Event:
    ev = get(ctx, event_id, lock=True)
    if ev.status == e.CANCELLED:
        raise Refused("event_cancelled")
    moved = _apply(ev, given)
    if ev.status == e.PUBLISHED:
        rules.ready(ev, store().tickets.of(ev.id))
    store().events.save(ev)
    if moved and ev.status == e.PUBLISHED:
        _schedule(ev)
        ctx.emit(Moved(event=ev.id, container=ev.container_id))
    ctx.changed("events.event", resource=ev.id)
    return ev


def _schedule(ev: e.Event) -> None:
    at = ev.starts_at - timedelta(days=1)
    if at > now():
        jobs.schedule(REMIND, {"id": str(ev.id), "starts_at": ev.starts_at.isoformat()}, container=ev.container_id,
                      at=at, key=f"events:remind:{ev.id}:{ev.starts_at.isoformat()}")


def publish(ctx: Context, event_id: Any) -> e.Event:
    ev = get(ctx, event_id, lock=True)
    if ev.status != e.DRAFT:
        raise Refused("event_not_draft")
    rules.ready(ev, store().tickets.of(ev.id))
    if ev.starts_at <= now():
        raise Rejected("starts_at", "start_passed")
    ev.status, ev.published_at = e.PUBLISHED, now()
    store().events.save(ev)
    _schedule(ev)
    ctx.changed("events.event", resource=ev.id)
    return ev


def cancel(ctx: Context, event_id: Any, reason: Any) -> tuple[e.Event, int]:
    from . import booking

    ev = get(ctx, event_id, lock=True)
    if ev.status == e.CANCELLED:
        raise Refused("event_cancelled")
    ev.reason = rules.text(reason, "reason", 500, needed=True)
    was = ev.status
    ev.status = e.CANCELLED
    store().events.save(ev)
    n = 0
    for r in store().registrations.of_event(ev.id, (e.PENDING, e.CONFIRMED)):
        booking.withdraw(ctx, r, note=ev.reason, refund=True, tell=False)
        n += 1
    if was == e.PUBLISHED:
        ctx.emit(Cancelled(event=ev.id, container=ev.container_id))
    ctx.changed("events.event", resource=ev.id)
    return ev, n


def remind(ctx: Context, event_id: Any, starts_at: str) -> str:
    ev = store().events.get(as_uuid(event_id, "id"))
    if ev is None or ev.status != e.PUBLISHED or ev.starts_at is None or ev.starts_at.isoformat() != starts_at:
        return "skipped"
    ctx.emit(Starting(event=ev.id, container=ev.container_id))
    return "reminded"


# -- tickets --------------------------------------------------------------------------------------------------------
def _ticket(t: e.TicketType, given: dict[str, Any]) -> None:
    if "name" in given:
        t.name = rules.text(given["name"], "name", 100, needed=True)
    if "price" in given:
        t.price = rules.money(given["price"])
    if given.get("currency"):
        cur = str(given["currency"]).upper()
        if len(cur) != 3 or not cur.isalpha():
            raise Rejected("currency", "invalid_currency")
        t.currency = cur
    if "quantity" in given:
        t.quantity = rules.count(given["quantity"], "quantity")
    if given.get("per_order") is not None:
        t.per_order = rules.count(given["per_order"], "per_order", high=e.MOST_PER_ORDER)
    for k in ("sales_start", "sales_end"):
        if k in given:
            setattr(t, k, rules.when(given[k], k))
    if "description" in given:
        t.description = rules.text(given["description"], "description", 1000)
    if given.get("on_sale") is not None:
        t.on_sale = bool(given["on_sale"])
    if t.sales_start and t.sales_end and t.sales_end <= t.sales_start:
        raise Rejected("sales_end", "ends_before_it_starts")


def add_ticket(ctx: Context, event_id: Any, given: dict[str, Any]) -> e.TicketType:
    ev = get(ctx, event_id)
    if ev.status == e.CANCELLED:
        raise Refused("event_cancelled")
    have = store().tickets.of(ev.id)
    if len(have) >= e.MOST_TYPES:
        raise Rejected("tickets", "too_many_tickets")
    t = e.TicketType(id=new_id(), event_id=ev.id, name="", position=len(have))
    _ticket(t, given)
    if not t.name:
        raise Rejected("name", "required")
    store().tickets.add(t)
    ctx.changed("events.event", resource=ev.id)
    return t


def ticket_of(ctx: Context, ticket_id: Any) -> tuple[e.Event, e.TicketType]:
    t = store().tickets.get(as_uuid(ticket_id, "ticket"))
    ev = store().events.get(t.event_id) if t else None
    if t is None or ev is None or ev.container_id != ctx.container.id:
        raise Refused("no_such_ticket")
    return ev, t


def update_ticket(ctx: Context, ticket_id: Any, given: dict[str, Any]) -> e.TicketType:
    ev, t = ticket_of(ctx, ticket_id)
    sold = store().registrations.taken(ev.id, t.id)
    if sold and ("price" in given or "currency" in given):
        if rules.money(given.get("price", t.price)) != t.price or (given.get("currency") or t.currency) != t.currency:
            raise Refused("ticket_has_registrations")
    _ticket(t, given)
    if t.quantity is not None and t.quantity < sold:
        raise Rejected("quantity", "fewer_than_taken")
    store().tickets.save(t)
    ctx.changed("events.event", resource=ev.id)
    return t


def remove_ticket(ctx: Context, ticket_id: Any) -> None:
    ev, t = ticket_of(ctx, ticket_id)
    if any(r.ticket_type_id == t.id for r in store().registrations.of_event(ev.id)):
        raise Refused("ticket_has_registrations")  # keep the record; take it off sale instead
    store().tickets.remove(t.id)
    ctx.changed("events.event", resource=ev.id)
