"""Timetables and their departures, and holding capacity on a departure. Writes take the place, so packages (freight
for its sailings and flights) keep timetables here as well as staff do."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from siliconie.geo.interface import api as geo
from siliconie.kernel import Conflict, Invalid, NotFound, new_id

from ..domain import entities as e
from ..domain import rules
from .ports import as_uuid, now, refusals, store


def get(timetable_id: Any, place: UUID | None = None) -> e.Timetable:
    try:
        found = store().timetables.get(as_uuid(timetable_id))
    except ValueError:
        found = None
    if found is None or (place is not None and found.container_id != place):
        raise NotFound(code="timetable_not_found")
    return found


def _apply(t: e.Timetable, given: dict[str, Any]) -> None:
    for k in ("origin", "destination"):
        if k in given:
            setattr(t, k, geo.address(given[k], k))
    with refusals():
        if "service" in given:
            t.service = rules.service(given["service"])
        if "name" in given:
            t.name = rules.text(given["name"], "name", 120, required=True)
        if "weekdays" in given:
            t.weekdays = rules.weekdays(given["weekdays"])
        if "times" in given:
            t.times = rules.times(given["times"])
        if "time_zone" in given:
            t.time_zone = rules.zone(given["time_zone"])
        if "minutes" in given:
            t.minutes = rules.minutes(given["minutes"])
        if "capacity" in given:
            t.capacity = rules.amounts(given["capacity"])
    for k in ("starts_on", "ends_on"):
        if k in given:
            value = given[k]
            setattr(t, k, value if isinstance(value, date) else None)
    if "asset" in given:
        t.asset_id = as_uuid(given["asset"]) if given["asset"] else None
    for k in ("public", "active"):
        if k in given:
            setattr(t, k, bool(given[k]))
    if t.starts_on and t.ends_on and t.ends_on < t.starts_on:
        raise Invalid(fields={"ends_on": "invalid"})


def add(place: UUID, given: dict[str, Any]) -> e.Timetable:
    t = e.Timetable(id=new_id(), container_id=place, service="", name="", origin={}, destination={}, weekdays=[],
                    times=[])
    _apply(t, {"name": "", "service": "", "origin": None, "destination": None, "weekdays": None, "times": None,
               **given})
    t.updated_at = now()
    store().timetables.add(t)
    return t


def change(timetable_id: Any, given: dict[str, Any], place: UUID | None = None) -> e.Timetable:
    """Change a timetable. Departures already made keep their times and what is held on them."""
    t = get(timetable_id, place)
    _apply(t, {k: v for k, v in given.items() if k != "service"})
    t.updated_at = now()
    store().timetables.save(t)
    return t


def _make(t: e.Timetable, start: date, end: date) -> None:
    with refusals():
        found = rules.runs(t, start, end)
    for leaves, arrives in found:
        store().departures.ensure(e.Departure(
            id=new_id(), container_id=t.container_id, service=t.service, origin=t.origin, destination=t.destination,
            departs_at=leaves, arrives_at=arrives, capacity=dict(t.capacity), timetable_id=t.id, asset_id=t.asset_id,
            public=t.public, time_zone=t.time_zone))


def departures(start: date, end: date, *, place: UUID | None = None, service: str = "", public: bool = False,
               origin: dict[str, Any] | None = None, destination: dict[str, Any] | None = None,
               room: dict[str, Decimal] | None = None) -> list[e.Departure]:
    """Departures leaving from ``start`` to ``end`` (days), of a place or every public one, still to come; made
    from the timetables first. ``origin`` and ``destination`` match by region (and district, when given);
    ``room`` keeps only departures that can still carry that much."""
    if end < start:
        raise Invalid(fields={"end": "invalid"})
    if (end - start).days > rules.LONGEST_RANGE:
        raise Invalid(fields={"end": "range_too_long"})
    for t in store().timetables.of(place, service, public=public):
        _make(t, start, end)
    utc = now().tzinfo
    first = max(datetime.combine(start - timedelta(days=1), datetime.min.time(), tzinfo=utc), now())
    last = datetime.combine(end + timedelta(days=2), datetime.min.time(), tzinfo=utc)
    found = [d for d in store().departures.between(first, last, place=place, service=service, public=public)
             if start <= d.departs_at.astimezone(ZoneInfo(d.time_zone)).date() <= end]
    if origin:
        found = [d for d in found if geo.covers(_area(origin), d.origin)]
    if destination:
        found = [d for d in found if geo.covers(_area(destination), d.destination)]
    if room:
        found = [d for d in found if d.status == e.SCHEDULED and rules.fits(d, room)]
    return found


def _area(where: dict[str, Any]) -> dict[str, Any]:
    regions = [where["region"]] if where.get("region") else []
    if not regions:
        raise Invalid(fields={"region": "required"})
    return {"regions": regions, "districts": [where["district"]] if where.get("district") else []}


def departure(departure_id: Any, place: UUID | None = None, *, locked: bool = False) -> e.Departure:
    try:
        did = as_uuid(departure_id)
    except ValueError:
        did = None
    found = (store().departures.locked(did) if locked else store().departures.get(did)) if did else None
    if found is None or (place is not None and found.container_id != place):
        raise NotFound(code="departure_not_found")
    return found


def add_departure(place: UUID, given: dict[str, Any]) -> e.Departure:
    """A run outside any timetable."""
    leaves, arrives = given.get("departs_at"), given.get("arrives_at")
    if not isinstance(leaves, datetime) or not isinstance(arrives, datetime) or arrives < leaves:
        raise Invalid(fields={"arrives_at": "invalid"})
    with refusals():
        d = e.Departure(id=new_id(), container_id=place, service=rules.service(given.get("service")),
                        origin=geo.address(given.get("origin"), "origin"),
                        destination=geo.address(given.get("destination"), "destination"), departs_at=leaves,
                        arrives_at=arrives, capacity=rules.amounts(given.get("capacity")),
                        public=bool(given.get("public")), note=rules.text(given.get("note"), "note", 300),
                        time_zone=rules.zone(given.get("time_zone") or "Africa/Dar_es_Salaam"))
    store().departures.add(d)
    return d


def set_status(departure_id: Any, status: str, place: UUID, note: str = "") -> e.Departure:
    """Cancel a departure, or say it left; either stops new holds."""
    d = departure(departure_id, place, locked=True)
    if status not in (e.CANCELLED, e.DEPARTED, e.SCHEDULED):
        raise Invalid(fields={"status": "invalid"})
    with refusals():
        d.note = rules.text(note, "note", 300) or d.note
    d.status = status
    store().departures.save(d)
    return d


def hold(departure_id: Any, amounts: dict[str, Any], holder_type: str, holder_id: Any) -> e.Hold:
    """Hold part of a departure for a booking. Conflict when it is full or no longer taking bookings."""
    with refusals():
        wanted = rules.amounts(amounts, "amounts")
    d = departure(departure_id, locked=True)
    if d.status != e.SCHEDULED or d.departs_at <= now():
        raise Conflict(code="departure_closed")
    if not rules.fits(d, wanted):
        raise Conflict(code="departure_full")
    h = e.Hold(id=new_id(), departure_id=d.id, amounts=wanted, holder_type=holder_type, holder_id=str(holder_id),
               created_at=now())
    store().holds.add(h)
    d.held = rules.add(d.held, wanted)
    store().departures.save(d)
    return h


def release(hold_id: Any) -> bool:
    """Let a hold go; whether there was one."""
    try:
        h = store().holds.get(as_uuid(hold_id))
    except ValueError:
        h = None
    if h is None:
        return False
    d = departure(h.departure_id, locked=True)
    d.held = rules.add(d.held, h.amounts, -1)
    store().departures.save(d)
    store().holds.delete(h.id)
    return True
