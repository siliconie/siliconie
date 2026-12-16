"""Planning trips and following them. Writes take the place, so other packages (logistics plans a driver's round
of shipments) plan here as well as staff do through routing's own operations."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from siliconie.assets.interface import api as assets
from siliconie.geo.interface import api as geo
from siliconie.kernel import Conflict, Context, Invalid, NotFound, new_id
from siliconie.roster.interface import api as roster

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import as_uuid, now, refusals, store


def _where(s: e.Stop) -> tuple[float, float] | None:
    """The stop's own point, or a rough one from its district or region."""
    return geo.where(s.address)[0]


def get(trip_id: Any, place: UUID | None = None, *, locked: bool = False) -> e.Trip:
    try:
        tid = as_uuid(trip_id)
    except ValueError:
        tid = None
    found = (store().trips.locked(tid) if locked else store().trips.get(tid)) if tid else None
    if found is None or (place is not None and found.container_id != place):
        raise NotFound(code="trip_not_found")
    return found


def _crew(place: UUID, crew: Any) -> UUID | None:
    if not crew:
        return None
    found = roster.member(crew)
    if found is None or found["place"] != place or not found["active"]:
        raise Conflict(code="trip_crew_unknown")
    return found["id"]


def _asset(place: UUID, asset: Any) -> UUID | None:
    if not asset:
        return None
    found = assets.asset(asset)
    if found is None or found["place"] != place or not found["active"]:
        raise Conflict(code="trip_asset_unknown")
    return found["id"]


def _stop(trip_id: UUID, i: int, s: Any) -> e.Stop:
    if not isinstance(s, dict):
        raise Invalid(fields={f"stops.{i}": "invalid"})
    address = geo.address(s.get("address"), f"stops.{i}.address")
    try:
        with refusals():
            return e.Stop(id=new_id(), trip_id=trip_id, position=i, kind=rules.kind(s.get("kind", e.VISIT)),
                          address=address, subject_type=rules.text(s.get("subject_type"), "subject_type", 80),
                          subject_ids=rules.subject_ids(s.get("subject_ids")),
                          note=rules.text(s.get("note"), "note", 300))
    except Invalid as exc:
        raise Invalid(fields={f"stops.{i}.{k}": v for k, v in exc.fields.items()}) from None


def _stops(trip_id: UUID, given: Any) -> list[e.Stop]:
    if not isinstance(given, list) or not given:
        raise Invalid(fields={"stops": "required"})
    if len(given) > rules.MAX_STOPS:
        raise Invalid(fields={"stops": "too_many_stops"})
    return [_stop(trip_id, i, s) for i, s in enumerate(given)]


def _arrange(t: e.Trip, optimise: bool) -> None:
    if optimise:
        t.stops = rules.ordered(t.stops, _where, geo.distance_km)
    for i, s in enumerate(t.stops):
        s.position = i
    t.distance_km = rules.length(t.stops, _where, geo.distance_km)


def _when(value: Any) -> datetime | None:
    return value if isinstance(value, datetime) else None


def plan(place: UUID, given: dict[str, Any], *, by: UUID | None = None) -> e.Trip:
    """A trip: ``stops`` (each ``kind``, ``address``, maybe ``subject_type`` and ``subject_ids``, ``note``), and
    maybe ``name``, ``crew``, ``asset``, ``planned_for``. ``optimise`` puts the pick-ups first and then each stop
    nearest the one before."""
    t = e.Trip(id=new_id(), container_id=place, created_by=by, created_at=now())
    with refusals():
        t.name = rules.text(given.get("name"), "name", 120)
    t.crew_id, t.asset_id = _crew(place, given.get("crew")), _asset(place, given.get("asset"))
    t.planned_for = _when(given.get("planned_for"))
    t.stops = _stops(t.id, given.get("stops"))
    _arrange(t, bool(given.get("optimise")))
    store().trips.add(t)
    return t


def change(trip_id: Any, given: dict[str, Any], place: UUID | None = None) -> e.Trip:
    """Change a planned trip: its name, crew, asset, time, or (``stops``, replacing them) its stops."""
    t = get(trip_id, place, locked=True)
    if t.status != e.PLANNED:
        raise Conflict(code="trip_not_planned")
    if "name" in given:
        with refusals():
            t.name = rules.text(given["name"], "name", 120)
    if "crew" in given:
        t.crew_id = _crew(t.container_id, given["crew"])
    if "asset" in given:
        t.asset_id = _asset(t.container_id, given["asset"])
    if "planned_for" in given:
        t.planned_for = _when(given["planned_for"])
    if "stops" in given:
        t.stops = _stops(t.id, given["stops"])
    _arrange(t, bool(given.get("optimise")))
    store().trips.save(t)
    return t


def start(trip_id: Any, place: UUID | None = None) -> e.Trip:
    t = get(trip_id, place, locked=True)
    if t.status in e.OVER:
        raise Conflict(code="trip_over")
    if t.status == e.PLANNED:
        t.status, t.started_at = e.STARTED, now()
        store().trips.save(t)
    return t


def cancel(trip_id: Any, place: UUID | None = None) -> e.Trip:
    t = get(trip_id, place, locked=True)
    if t.status in e.OVER:
        raise Conflict(code="trip_over")
    t.status, t.finished_at = e.CANCELLED, now()
    store().trips.save(t)
    return t


def _record(ctx: Context, t: e.Trip, s: e.Stop, status: str, reason: str) -> bool:
    with refusals():
        reason = rules.text(reason, "reason", 300, required=status == e.SKIPPED and s.status not in e.SETTLED)
        moved = rules.progress(s.status, status)
    if moved == s.status:
        return False
    at = now()
    s.status = moved
    if s.arrived_at is None:
        s.arrived_at = at
    if moved in e.SETTLED:
        s.done_at, s.reason = at, reason
    if t.status == e.PLANNED:
        t.status, t.started_at = e.STARTED, at
    finished = all(x.status in e.SETTLED for x in t.stops)
    if finished:
        t.status, t.finished_at = e.FINISHED, at
    store().trips.save(t)
    ctx.emit(ev.StopRecorded(trip=t.id, stop=s.id, place=t.container_id, kind=s.kind, status=s.status,
                             subject_type=s.subject_type, subject_ids=s.subject_ids))
    if finished:
        ctx.emit(ev.TripFinished(trip=t.id, place=t.container_id))
    return True


def record(ctx: Context, trip_id: Any, stop_id: Any, status: str, reason: str = "", *,
           place: UUID | None = None, person: UUID | None = None) -> e.Trip:
    """Move a stop on: arrived, done or skipped (saying why). Of the place's trip, or with ``person``, of a trip
    they go on."""
    t = get(trip_id, place, locked=True)
    if person is not None:
        crew = roster.member(t.crew_id) if t.crew_id else None
        if crew is None or crew["person"] != person:
            raise NotFound(code="trip_not_found")
    if t.status in e.OVER:
        raise Conflict(code="trip_over")
    s = next((x for x in t.stops if str(x.id) == str(stop_id)), None)
    if s is None:
        raise NotFound(code="stop_not_found")
    _record(ctx, t, s, status, reason)
    return t


def settle(ctx: Context, place: UUID, subject_type: str, subject_id: Any, kind: str, status: str,
           reason: str = "") -> int:
    """Move on the stops of a kind for something (a shipment picked up, delivered or failed) on the place's trips
    not over. Answers how many stops moved."""
    moved = 0
    for found in store().trips.with_subject(place, subject_type, str(subject_id)):
        t = get(found.id, locked=True)
        for s in t.stops:
            if t.status not in e.OVER and s.kind == kind and s.subject_type == subject_type \
                    and str(subject_id) in s.subject_ids:
                moved += _record(ctx, t, s, status, reason or "-")
    return moved


def mine(person: UUID) -> list[e.Trip]:
    crews = [c["id"] for c in roster.of_person(person) if c["active"]]
    return store().trips.of_crew(crews) if crews else []
