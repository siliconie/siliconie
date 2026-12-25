"""Tours and their departures, set up by the place's staff."""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .ports import as_uuid, now, store, today, zone

REMIND = "tours.departure.remind"
WORDS = ("summary", "description", "region")
LIMITS = {"summary": 300, "description": 10_000, "region": 120}


def tour(ctx: Context, key: Any) -> e.Tour:
    x = store().tours.get(as_uuid(key, "tour") or UUID(int=0))
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_tour")
    return x


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80] or "tour"


def set_tour(ctx: Context, key: Any, given: dict[str, Any]) -> e.Tour:
    if key is None:
        x = e.Tour(id=new_id(), container_id=ctx.container.id, title="", slug="",
                   currency=str(ctx.settings("tours.currency") or "USD"), created_at=now())
        new = True
    else:
        x, new = tour(ctx, key), False
    if new or "title" in given:
        x.title = rules.text(given.get("title"), "title", 160, needed=True)
    if new or "slug" in given:
        x.slug = _slug(str(given.get("slug") or x.title))
        other = store().tours.with_slug(x.container_id, x.slug)
        if other is not None and other.id != x.id:
            raise Rejected("slug", "tour_slug_taken")
    for k in WORDS:
        if k in given:
            setattr(x, k, rules.text(given[k], k, LIMITS[k]))
    if "category" in given:
        if given["category"] not in e.CATEGORIES:
            raise Rejected("category", "invalid_tour_category")
        x.category = given["category"]
    if "difficulty" in given:
        if given["difficulty"] not in e.DIFFICULTIES:
            raise Rejected("difficulty", "invalid_tour_difficulty")
        x.difficulty = given["difficulty"]
    if "booking_mode" in given:
        if given["booking_mode"] not in (e.INSTANT, e.REQUEST):
            raise Rejected("booking_mode", "invalid_booking_mode")
        x.booking_mode = given["booking_mode"]
    if "adult_price" in given:
        x.adult_price = rules.money(given["adult_price"], "adult_price")
    if "child_price" in given:
        x.child_price = rules.money(given["child_price"], "child_price") if given["child_price"] not in (None, "") \
            else None
    for k, low, high in (("duration_days", 1, e.MOST_DAYS), ("group_max", 1, 500), ("deposit_percent", 0, 100),
                         ("balance_due_days", 0, 180), ("hold_hours", 1, 336)):
        if k in given:
            setattr(x, k, rules.whole(given[k], k, low, high))
    if "min_age" in given:
        x.min_age = rules.whole(given["min_age"], "min_age", 0, 99) if given["min_age"] not in (None, "") else None
    for k in ("destinations", "inclusions", "exclusions"):
        if k in given:
            setattr(x, k, rules.words(given[k], k))
    if "itinerary" in given or "duration_days" in given:
        x.itinerary = rules.itinerary(given.get("itinerary", x.itinerary), x.duration_days)
    if "cancellation" in given:
        x.cancellation = rules.cancellation(given["cancellation"])
    if "status" in given:
        if given["status"] not in (e.DRAFT, e.PUBLISHED, e.ARCHIVED):
            raise Rejected("status", "invalid")
        if given["status"] == e.PUBLISHED and x.adult_price <= 0:
            raise Rejected("adult_price", "tour_needs_a_price")
        x.status = given["status"]
    (store().tours.add if new else store().tours.save)(x)
    ctx.changed("tours.tour", resource=x.id)
    return x


def departure(ctx: Context, key: Any, *, lock: bool = False) -> e.Departure:
    k = as_uuid(key, "departure") or UUID(int=0)
    x = store().departures.locked(k) if lock else store().departures.get(k)
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_departure")
    return x


def _remind(ctx: Context, d: e.Departure) -> None:
    days = int(ctx.settings("tours.reminder_days") or 3)
    at = datetime.combine(d.starts_on - timedelta(days=days), time(9), tzinfo=zone(ctx))
    if at > now():
        jobs.schedule(REMIND, {"id": str(d.id), "starts_on": str(d.starts_on)}, container=d.container_id, at=at,
                      key=f"{REMIND}:{d.id}:{d.starts_on}")


def set_departure(ctx: Context, key: Any, given: dict[str, Any]) -> e.Departure:
    if key is None:
        t = tour(ctx, given.get("tour"))
        x = e.Departure(id=new_id(), tour_id=t.id, container_id=t.container_id, starts_on=today(ctx),
                        ends_on=today(ctx), seats=t.group_max, created_at=now())
        new = True
    else:
        x, new = departure(ctx, key, lock=True), False
        t = store().tours.get(x.tour_id)
        if x.status != e.SCHEDULED:
            raise Refused("departure_not_scheduled")
    if new or "starts_on" in given:
        starts = given.get("starts_on")
        if starts is None or starts <= today(ctx):
            raise Rejected("starts_on", "departure_in_the_past")
        x.starts_on = starts
        x.ends_on = starts + timedelta(days=t.duration_days - 1)
    if "seats" in given:
        x.seats = rules.whole(given["seats"], "seats", 1, 1000)
        if not new and x.seats < store().bookings.seats_taken(x.id):
            raise Rejected("seats", "fewer_seats_than_booked")
    if "price" in given:
        x.price = rules.money(given["price"], "price") if given["price"] not in (None, "") else None
    if "guide" in given:
        x.guide_id = as_uuid(given["guide"], "guide")
    for k, limit in (("vehicle", 120), ("notes", 1000)):
        if k in given:
            setattr(x, k, rules.text(given[k], k, limit))
    (store().departures.add if new else store().departures.save)(x)
    _remind(ctx, x)
    ctx.changed("tours.departure", resource=x.id)
    return x


def seats_left(d: e.Departure) -> int:
    return max(d.seats - store().bookings.seats_taken(d.id), 0)


def price_of(t: e.Tour, d: e.Departure) -> tuple[Decimal, Decimal]:
    adult = d.price if d.price is not None else t.adult_price
    child = t.child_price if t.child_price is not None else adult
    return adult, child
