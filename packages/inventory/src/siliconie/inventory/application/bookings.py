"""Booking services by the slot. A service with ``hours`` in its details is booked for one of its slots: each window
of its hours is cut into slots ``duration_minutes`` long, in the place's time zone (``inventory.time_zone``), and
each slot takes ``capacity`` people at once. A slot is held while the buyer pays (as stock is), then booked;
a hold that runs out frees the slot without anything to do."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from .ports import now, store

MAX_DAYS = 31
MAX_MINUTES = 24 * 60


def zone(ctx: Context) -> ZoneInfo:
    return ZoneInfo(str(ctx.settings("inventory.time_zone") or "Africa/Dar_es_Salaam"))


def bookable(item: e.Item) -> bool:
    return item.kind == e.SERVICE and bool((item.details or {}).get("hours"))


def _service(item_id: UUID) -> e.Item:
    item = store().items.get(item_id)
    if item is None or not bookable(item):
        raise NotFound(code="service_not_bookable")
    return item


def _slots(item: e.Item, tz: ZoneInfo, first: date, days: int) -> list[tuple[datetime, datetime]]:
    length = int(item.details.get("duration_minutes") or 60)
    out = []
    for n in range(days):
        day = first + timedelta(days=n)
        for w in item.details["hours"]:
            if day.weekday() not in w["days"]:
                continue
            start, end = rules.minutes_of(w["from"]), rules.minutes_of(w["to"])
            m = start
            while m + length <= end:
                at = datetime.combine(day, time(m // 60, m % 60), tzinfo=tz)
                out.append((at, at + timedelta(minutes=length)))
                m += length
    return sorted(set(out))


def slots(ctx: Context, item_id: UUID, first: date | None = None, days: int = 7) -> list[dict[str, Any]]:
    """A service's slots from ``first`` (today, where the place is) for ``days`` days, each with how many places are
    left. Slots already begun are left out."""
    item = _service(item_id)
    tz = zone(ctx)
    at = now()
    first = first or at.astimezone(tz).date()
    days = min(max(int(days), 1), MAX_DAYS)
    found = _slots(item, tz, first, days)
    if not found:
        return []
    taken: dict[datetime, Decimal] = {}
    for b in store().bookings.taken(item.id, found[0][0], found[-1][1], at):
        taken[b.starts_at] = taken.get(b.starts_at, e.ZERO) + b.quantity
    capacity = Decimal(int(item.details.get("capacity") or 1))
    return [{"starts_at": s, "ends_at": end, "left": max(capacity - taken.get(s, e.ZERO), e.ZERO)}
            for s, end in found if s > at]


def _when(value: Any) -> datetime:
    try:
        found = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    except ValueError:
        raise Invalid(fields={"slot": "invalid"}) from None
    if found.tzinfo is None:
        raise Invalid(fields={"slot": "invalid"})
    return found


def extend(ctx: Context, reference: str, until: datetime) -> int:
    """Keep a reference's held slots until ``until``."""
    s = store()
    moved = 0
    for b in s.bookings.of(ctx.container.id, reference):
        if b.status == e.HELD:
            b.expires_at = until
            s.bookings.save(b)
            moved += 1
    return moved


def hold(ctx: Context, variant_id: UUID, starts_at: Any, quantity: Decimal, reference: str, person: UUID | None,
         minutes: int) -> e.Booking:
    """Hold a slot of a service for ``reference`` while it is paid for. Holding it again for the same reference
    answers the same hold."""
    variant_id = UUID(str(variant_id))
    s = store()
    for b in s.bookings.of(ctx.container.id, reference):
        if b.variant_id == variant_id and b.status in (e.HELD, e.BOOKED):
            return b
    v = s.variants.get(variant_id)
    item = s.items.locked(v.item_id) if v is not None else None  # one hold at a time for the service
    if item is None or item.container_id != ctx.container.id or not bookable(item):
        raise NotFound(code="service_not_bookable")
    start = _when(starts_at)
    tz = zone(ctx)
    day = start.astimezone(tz).date()
    match = [x for x in _slots(item, tz, day, 1) if x[0] == start]
    at = now()
    if not match or start <= at:
        raise Conflict(code="slot_not_offered")
    capacity = Decimal(int(item.details.get("capacity") or 1))
    taken = sum((b.quantity for b in s.bookings.taken(item.id, start, start + timedelta(seconds=1), at)), e.ZERO)
    if taken + quantity > capacity:
        raise Conflict(code="slot_full")
    found = e.Booking(id=new_id(), container_id=ctx.container.id, item_id=item.id, variant_id=variant_id,
                      starts_at=start, ends_at=match[0][1], quantity=quantity, reference=reference, person=person,
                      expires_at=at + timedelta(minutes=min(max(int(minutes), 1), MAX_MINUTES)), created_at=at)
    s.bookings.add(found)
    return found


def _move(ctx: Context, reference: str, start: str, to: str) -> list[e.Booking]:
    out = []
    for b in store().bookings.of(ctx.container.id, reference):
        if b.status == start:
            b.status = to
            if to == e.BOOKED:
                b.expires_at = None
            store().bookings.save(b)
            out.append(b)
    return out


def confirm(ctx: Context, reference: str) -> list[e.Booking]:
    """What ``reference`` holds was paid for: its slots are booked."""
    return _move(ctx, reference, e.HELD, e.BOOKED)


def release(ctx: Context, reference: str) -> list[e.Booking]:
    """Let go of what ``reference`` holds."""
    return _move(ctx, reference, e.HELD, e.RELEASED)


def cancel(ctx: Context, reference: str) -> list[e.Booking]:
    """Free the slots ``reference`` booked, such as for an order called off."""
    return _move(ctx, reference, e.BOOKED, e.RELEASED)


def day(ctx: Context, first: date | None, days: int = 1) -> list[e.Booking]:
    """The place's booked slots from ``first`` (today) for some days, by start."""
    tz = zone(ctx)
    first = first or now().astimezone(tz).date()
    start = datetime.combine(first, time(0), tzinfo=tz)
    return store().bookings.between(ctx.container.id, start, start + timedelta(days=min(max(int(days), 1), MAX_DAYS)))
