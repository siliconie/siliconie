"""Booking: the open slots, booking one (paying a deposit where the service asks), approval, moving and cancelling,
and marking a booking done or a no-show."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id
from siliconie.kernel.isolation import system_context

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Cancelled, Confirmed, Declined, Done, Reminder
from .ports import as_uuid, checkout, now, store
from .setup import service

EXPIRE, REMIND = "bookings.booking.expire", "bookings.booking.remind"


def _step(ctx: Context) -> int:
    return int(ctx.settings("bookings.step_minutes") or 30)


def offered(ctx: Context, key: UUID) -> e.Service:
    """An active service the person asking may book."""
    s = store().services.get(key)
    if s is None or s.container_id != ctx.container.id or s.status != e.ACTIVE:
        raise Refused("no_such_service")
    if s.open_to == e.MEMBERS and not containers.is_member(ctx.actor.id, s.container_id, through_ancestors=True):
        raise Refused("no_such_service")
    return s


def _resources(s: e.Service, only: UUID | None = None) -> list[e.Resource]:
    out = []
    for raw in s.resources:
        r = store().resources.get(UUID(raw))
        if r is not None and r.status == e.ACTIVE and (only is None or r.id == only):
            out.append(r)
    return out


def _left(s: e.Service, r: e.Resource, starts: datetime, ends: datetime, *, skip: UUID | None = None,
          blocks: list[e.Block] | None = None, taken: list[e.Booking] | None = None) -> int:
    """Seats left in a slot of a resource: none when it is away or booked for something else then."""
    pad = timedelta(minutes=s.buffer_minutes)
    for b in blocks if blocks is not None else store().blocks.of(r.id, starts - pad, ends + pad):
        if rules.overlaps(starts, ends + pad, b.starts_at, b.ends_at):
            return 0
    used = 0
    for b in taken if taken is not None else store().bookings.taking(r.id, starts - timedelta(days=1),
                                                                       ends + timedelta(days=1)):
        if b.id == skip or not rules.overlaps(starts, ends + pad, b.starts_at, b.ends_at + pad):
            continue
        if b.service_id == s.id and b.starts_at == starts:
            used += b.seats
        else:
            return 0
    return max(0, s.capacity - used)


def slots(ctx: Context, s: e.Service, first: date, last: date, *, resource: UUID | None = None,
          staff: bool = False) -> list[dict[str, Any]]:
    if last < first or (last - first).days >= e.MOST_DAYS:
        raise Rejected("until", "too_many_days")
    at = now()
    soonest = at if staff else at + timedelta(minutes=s.lead_minutes)
    latest = at + timedelta(days=s.horizon_days)
    out = []
    for r in _resources(s, resource):
        since = datetime.combine(first - timedelta(days=1), datetime.min.time()).replace(tzinfo=at.tzinfo)
        until = datetime.combine(last + timedelta(days=2), datetime.min.time()).replace(tzinfo=at.tzinfo)
        blocks, taken = store().blocks.of(r.id, since, until), store().bookings.taking(r.id, since, until)
        for starts, ends in rules.slots(r.hours, r.time_zone, first, last, s.minutes, _step(ctx)):
            if starts < soonest or (not staff and starts > latest):
                continue
            left = _left(s, r, starts, ends, blocks=blocks, taken=taken)
            if left:
                out.append({"resource": r.id, "resource_name": r.name, "starts_at": starts, "ends_at": ends,
                            "local": rules.local(starts, r.time_zone), "left": left})
    out.sort(key=lambda x: (x["starts_at"], x["resource_name"]))
    return out


def _when(value: Any, name: str = "starts_at") -> datetime:
    if isinstance(value, datetime):
        at = value
    else:
        try:
            at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            raise Rejected(name, "invalid") from None
    if at.tzinfo is None:
        raise Rejected(name, "needs_time_zone")
    return at


def _place(s: e.Service, starts: datetime, seats: int, resource: UUID | None, *, staff: bool,
           skip: UUID | None = None) -> e.Resource:
    """The resource that takes a booking at ``starts``: the one asked for, or the first free one."""
    if seats < 1 or seats > s.capacity:
        raise Rejected("seats", "out_of_range")
    if not staff:
        at = now()
        if starts < at + timedelta(minutes=s.lead_minutes):
            raise Refused("too_soon_to_book")
        if starts > at + timedelta(days=s.horizon_days):
            raise Refused("too_far_ahead")
    ends = starts + timedelta(minutes=s.minutes)
    found = _resources(s, resource)
    if resource is not None and not found:
        raise Rejected("resource", "no_such_resource_here")
    for r in found:
        r = store().resources.locked(r.id)  # one booking at a time per resource
        if rules.fits(r.hours, r.time_zone, starts, ends) and _left(s, r, starts, ends, skip=skip) >= seats:
            return r
    raise Refused("slot_taken")


def _confirm(ctx: Context, b: e.Booking) -> None:
    s, r = store().services.get(b.service_id), store().resources.get(b.resource_id)
    b.status = e.CONFIRMED
    store().bookings.save(b)
    ctx.emit(Confirmed(booking=b.id, container=b.container_id, person=b.person_id, service=s.name,
                       starts_at=b.starts_at, when=rules.local(b.starts_at, r.time_zone)))
    _remind_later(b)


def _remind_later(b: e.Booking) -> None:
    at = b.starts_at - timedelta(days=1)
    if at > now():
        jobs.schedule(REMIND, {"id": str(b.id), "starts_at": b.starts_at.isoformat()}, container=b.container_id,
                      at=at, key=f"bookings:remind:{b.id}:{b.starts_at.isoformat()}")


def book(ctx: Context, key: UUID, given: dict[str, Any], *, staff: bool = False) -> tuple[e.Booking, str]:
    """Book a slot. Staff book for someone, with no deposit; a person books for themself."""
    s = service(ctx, key) if staff else offered(ctx, key)
    if staff and s.status != e.ACTIVE:
        raise Refused("no_such_service")
    starts = _when(given.get("starts_at"))
    seats = rules.number(given.get("seats") or 1, "seats", 1, 1000)
    r = _place(s, starts, seats, as_uuid(given.get("resource"), "resource"), staff=staff)
    b = e.Booking(id=new_id(), container_id=s.container_id, service_id=s.id, resource_id=r.id, starts_at=starts,
                  ends_at=starts + timedelta(minutes=s.minutes), seats=seats, currency=s.currency,
                  created_by=ctx.actor.id, created_at=now(), note=rules.text(given.get("note"), "note", 500))
    if staff:
        b.person_id = as_uuid(given.get("person"), "person")
        b.name = rules.text(given.get("name"), "name", 120, needed=b.person_id is None)
        b.phone = rules.text(given.get("phone"), "phone", 40)
    else:
        b.person_id = ctx.actor.id
        b.amount = s.deposit * seats
    store().bookings.add(b)
    next_url = ""
    if b.amount > 0:
        how = checkout()
        if how is None:
            raise Refused("deposits_unavailable")
        pay = given.get("pay") or {}
        account = rules.text(pay.get("account"), "account", 100, needed=True)
        started = how.start(ctx, b.amount, b.currency, account, reference=str(b.id),
                            description=f"{s.name} - deposit"[:100], method=str(pay.get("method") or ""),
                            network=str(pay.get("network") or ""), person=ctx.actor.id, payer=pay.get("payer"),
                            return_url=str(pay.get("return_url") or ""))
        b.payment_id = as_uuid(started.get("id"), "payment")
        store().bookings.save(b)
        next_url = str(started.get("next_url") or "")
        if started.get("status") == "succeeded":
            _after_payment(ctx, b, s)
        elif started.get("status") == "failed":
            b.status, b.note = e.CANCELLED, str(started.get("detail") or "payment failed")[:500]
            store().bookings.save(b)
        else:
            jobs.schedule(EXPIRE, {"id": str(b.id)}, container=b.container_id,
                          at=now() + timedelta(minutes=e.HOLD_MINUTES), key=f"bookings:expire:{b.id}")
    elif s.needs_approval and not staff:
        b.status = e.REQUESTED
        store().bookings.save(b)
    else:
        _confirm(ctx, b)
    ctx.changed("bookings.booking", resource=b.id)
    return b, next_url


def _after_payment(ctx: Context, b: e.Booking, s: e.Service) -> None:
    b.paid = True
    if s.needs_approval:
        b.status = e.REQUESTED
        store().bookings.save(b)
    else:
        _confirm(ctx, b)


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Booking:
    k = as_uuid(key, "booking") or UUID(int=0)
    b = store().bookings.locked(k) if lock else store().bookings.get(k)
    if b is None or b.container_id != ctx.container.id:
        raise Refused("no_such_booking")
    return b


def mine(ctx: Context, key: Any, *, lock: bool = False) -> e.Booking:
    b = get(ctx, key, lock=lock)
    if b.person_id != ctx.actor.id:
        raise Refused("no_such_booking")
    return b


def _refund(ctx: Context, b: e.Booking) -> None:
    if b.paid and b.amount > 0 and b.payment_id is not None:
        how = checkout()
        if how is not None and how.refund(ctx, b.payment_id):
            b.note = (b.note + " (deposit refunded)").strip()[:500]
        else:
            b.note = (b.note + " (refund the deposit by hand)").strip()[:500]


def _event_of(b: e.Booking, kind: Any, **more: Any) -> Any:
    s, r = store().services.get(b.service_id), store().resources.get(b.resource_id)
    return kind(booking=b.id, container=b.container_id, person=b.person_id, service=s.name, starts_at=b.starts_at,
                when=rules.local(b.starts_at, r.time_zone), **more)


def approve(ctx: Context, key: Any) -> e.Booking:
    b = get(ctx, key, lock=True)
    if b.status != e.REQUESTED:
        raise Refused("booking_not_waiting")
    _confirm(ctx, b)
    ctx.changed("bookings.booking", resource=b.id)
    return b


def decline(ctx: Context, key: Any, note: str = "") -> e.Booking:
    b = get(ctx, key, lock=True)
    if b.status not in (e.REQUESTED, e.HELD):
        raise Refused("booking_not_waiting")
    b.status = e.DECLINED
    b.note = (b.note + " " + rules.text(note, "note", 300)).strip()[:500]
    _refund(ctx, b)
    store().bookings.save(b)
    ctx.emit(_event_of(b, Declined))
    ctx.changed("bookings.booking", resource=b.id)
    return b


def cancel(ctx: Context, key: Any, *, own: bool, note: str = "") -> e.Booking:
    """Staff cancel and the deposit is refunded. A person cancelling in good time gets it back; late, the place
    keeps it."""
    b = mine(ctx, key, lock=True) if own else get(ctx, key, lock=True)
    if b.status not in e.TAKEN:
        raise Refused("booking_not_open")
    s = store().services.get(b.service_id)
    in_time = now() <= b.starts_at - timedelta(hours=s.cancel_hours)
    if own and b.starts_at <= now():
        raise Refused("booking_started")
    b.status = e.CANCELLED
    b.note = (b.note + " " + rules.text(note, "note", 300)).strip()[:500]
    if not own or in_time:
        _refund(ctx, b)
    elif b.paid:
        b.note = (b.note + " (cancelled late: the deposit is kept)").strip()[:500]
    store().bookings.save(b)
    ctx.emit(_event_of(b, Cancelled, by_person=own))
    ctx.changed("bookings.booking", resource=b.id)
    return b


def move(ctx: Context, key: Any, starts_at: Any, resource: Any = None, *, own: bool) -> e.Booking:
    """Move a booking to another free slot. A person moves their own before the cancel window."""
    b = mine(ctx, key, lock=True) if own else get(ctx, key, lock=True)
    if b.status not in e.TAKEN:
        raise Refused("booking_not_open")
    s = store().services.get(b.service_id)
    if own and now() > b.starts_at - timedelta(hours=s.cancel_hours):
        raise Refused("too_late_to_move")
    starts = _when(starts_at)
    r = _place(s, starts, b.seats, as_uuid(resource, "resource"), staff=not own, skip=b.id)
    b.starts_at, b.ends_at, b.resource_id = starts, starts + timedelta(minutes=s.minutes), r.id
    store().bookings.save(b)
    if b.status == e.CONFIRMED:
        ctx.emit(_event_of(b, Confirmed))
        _remind_later(b)
    ctx.changed("bookings.booking", resource=b.id)
    return b


def mark(ctx: Context, key: Any, *, no_show: bool) -> e.Booking:
    b = get(ctx, key, lock=True)
    if b.status != e.CONFIRMED:
        raise Refused("booking_not_confirmed")
    if b.starts_at > now():
        raise Refused("booking_not_started")
    b.status = e.NO_SHOW if no_show else e.DONE
    store().bookings.save(b)
    ctx.emit(Done(booking=b.id, container=b.container_id, person=b.person_id, no_show=no_show))
    ctx.changed("bookings.booking", resource=b.id)
    return b


def arrive(ctx: Context, key: Any) -> e.Booking:
    """Someone came for their booking, up to half a day early: it is done. Another package calls this when it
    starts what the booking was for, a clinic visit say."""
    b = get(ctx, key, lock=True)
    if b.status != e.CONFIRMED:
        raise Refused("booking_not_confirmed")
    if b.starts_at - now() > timedelta(hours=12):
        raise Refused("booking_not_today")
    b.status = e.DONE
    store().bookings.save(b)
    ctx.emit(Done(booking=b.id, container=b.container_id, person=b.person_id, no_show=False))
    ctx.changed("bookings.booking", resource=b.id)
    return b


def paid(ctx: Context, key: UUID) -> None:
    b = store().bookings.locked(key)
    if b is None:
        return
    with system_context(b.container_id) as there:
        if b.status == e.HELD:
            _after_payment(there, b, store().services.get(b.service_id))
        elif b.status in (e.CANCELLED, e.DECLINED):
            b.note = (b.note + " (paid after it lapsed; refund it)").strip()[:500]
            store().bookings.save(b)


def unpaid(ctx: Context, key: UUID, detail: str = "") -> None:
    b = store().bookings.locked(key)
    if b is not None and b.status == e.HELD:
        b.status, b.note = e.CANCELLED, (detail or "payment failed")[:500]
        store().bookings.save(b)


def expire(ctx: Context, key: UUID) -> str:
    b = store().bookings.locked(key)
    if b is None or b.status != e.HELD:
        return "skipped"
    b.status, b.note = e.CANCELLED, "deposit not paid in time"
    store().bookings.save(b)
    return "released"


def remind(ctx: Context, key: UUID, starts_at: str) -> str:
    b = store().bookings.get(key)
    try:
        due = datetime.fromisoformat(starts_at)
    except ValueError:
        return "skipped"
    if b is None or b.status != e.CONFIRMED or b.starts_at != due:  # moved or cancelled since
        return "skipped"
    ctx.emit(_event_of(b, Reminder))
    return "reminded"

