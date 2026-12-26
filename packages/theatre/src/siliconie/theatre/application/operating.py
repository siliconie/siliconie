"""Theatres, operations booked on their lists, the safety checklist, the operation record and the figures."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Finished
from .ports import as_uuid, health, now, store, zone


def set_room(ctx: Context, key: Any, given: dict[str, Any]) -> e.Room:
    rid = as_uuid(key, "id")
    if rid is None:
        r = e.Room(id=new_id(), container_id=ctx.container.id, name="")
    else:
        r = room(ctx, rid)
    if "name" in given or rid is None:
        r.name = rules.text(given.get("name", r.name), "name", 80, needed=True)
    if "active" in given:
        r.active = bool(given["active"])
    (store().rooms.add if rid is None else store().rooms.save)(r)
    ctx.changed("theatre.room", resource=r.id)
    return r


def room(ctx: Context, key: Any) -> e.Room:
    rid = as_uuid(key, "theatre")
    r = store().rooms.get(rid) if rid else None
    if r is None or r.container_id != ctx.container.id:
        raise Refused("no_such_theatre")
    return r


def _slot(ctx: Context, r: e.Room, at: Any, mins: int, urgency: str, skip: Any = None) -> datetime:
    if not isinstance(at, datetime):
        raise Rejected("scheduled_at", "invalid_operation_time")
    if not r.active:
        raise Refused("theatre_closed")
    others = store().operations.between(ctx.container.id, at - timedelta(days=1), at + timedelta(minutes=mins),
                                        room=r.id, statuses=e.OPEN)
    if urgency != "emergency" and rules.clashes(at, mins, others, skip):
        raise Refused("theatre_booked_then")
    return at


def book(ctx: Context, given: dict[str, Any]) -> e.Operation:
    place = ctx.container.id
    vid = as_uuid(given.get("visit"), "visit")
    v = health().visit(place, vid) if vid else None
    if v is None:
        raise Refused("no_such_visit")
    if v["status"] == "cancelled":
        raise Refused("visit_cancelled")
    r = room(ctx, given.get("theatre"))
    urgency = rules.choice(given.get("urgency") or "elective", "urgency", e.URGENCIES, "invalid_urgency")
    mins = rules.minutes(given.get("minutes") or 60)
    at = now()
    o = e.Operation(id=new_id(), container_id=place, number="", visit_id=v["id"], patient_id=v["patient"],
                    room_id=r.id, procedure=rules.text(given.get("procedure"), "procedure", 200, needed=True),
                    code=rules.text(given.get("code"), "code", 20), urgency=urgency,
                    scheduled_at=_slot(ctx, r, given.get("scheduled_at"), mins, urgency), minutes=mins,
                    surgeon_id=as_uuid(given.get("surgeon"), "surgeon") or ctx.actor.id,
                    anaesthetist_id=as_uuid(given.get("anaesthetist"), "anaesthetist"), booked_by=ctx.actor.id,
                    booked_at=at)
    o.number = f"OP-{at.year}-{store().operations.next_number(place, at.year):05d}"
    store().operations.add(o)
    health().looked(ctx, o.patient_id, "changed", f"operation {o.number} booked")
    ctx.changed("theatre.operation", resource=o.id)
    return o


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Operation:
    oid = as_uuid(key, "id")
    o = (store().operations.locked if lock else store().operations.get)(oid) if oid else None
    if o is None or o.container_id != ctx.container.id:
        raise Refused("no_such_operation")
    return o


def reschedule(ctx: Context, key: Any, given: dict[str, Any]) -> e.Operation:
    o = get(ctx, key, lock=True)
    if o.status != e.BOOKED:
        raise Refused("operation_under_way")
    r = room(ctx, given.get("theatre") or o.room_id)
    mins = rules.minutes(given["minutes"]) if given.get("minutes") is not None else o.minutes
    o.scheduled_at = _slot(ctx, r, given.get("scheduled_at") or o.scheduled_at, mins, o.urgency, skip=o.id)
    o.room_id, o.minutes = r.id, mins
    store().operations.save(o)
    health().looked(ctx, o.patient_id, "changed", f"operation {o.number} moved")
    ctx.changed("theatre.operation", resource=o.id)
    return o


def cancel(ctx: Context, key: Any, reason: Any) -> e.Operation:
    o = get(ctx, key, lock=True)
    if o.status not in (e.BOOKED, e.CHECKED_IN):
        raise Refused("operation_under_way" if o.status == e.IN_THEATRE else "operation_done")
    o.cancel_reason = rules.text(reason, "reason", 300, needed=True)
    o.status = e.CANCELLED
    store().operations.save(o)
    health().looked(ctx, o.patient_id, "changed", f"operation {o.number} cancelled")
    ctx.changed("theatre.operation", resource=o.id)
    return o


def _check(ctx: Context, o: e.Operation, phase: str, given: Any) -> None:
    answers = rules.answers(phase, given)
    if "no" in answers.values():
        raise Refused("safety_check_failed")
    o.checks = {**o.checks, phase: {"answers": answers, "by": str(ctx.actor.id), "at": now().isoformat()}}


def sign_in(ctx: Context, key: Any, answers: Any) -> e.Operation:
    """Before anaesthesia: the patient is checked in once every sign-in check is done."""
    o = get(ctx, key, lock=True)
    if o.status != e.BOOKED:
        raise Refused("not_booked")
    _check(ctx, o, "sign_in", answers)
    o.status = e.CHECKED_IN
    store().operations.save(o)
    health().looked(ctx, o.patient_id, "changed", f"operation {o.number} signed in")
    ctx.changed("theatre.operation", resource=o.id)
    return o


def time_out(ctx: Context, key: Any, answers: Any) -> e.Operation:
    """Before the first cut: the operation starts once every time-out check is done."""
    o = get(ctx, key, lock=True)
    if o.status != e.CHECKED_IN:
        raise Refused("not_signed_in")
    _check(ctx, o, "time_out", answers)
    o.status, o.started_at = e.IN_THEATRE, now()
    store().operations.save(o)
    health().looked(ctx, o.patient_id, "changed", f"operation {o.number} started")
    ctx.changed("theatre.operation", resource=o.id)
    return o


def finish(ctx: Context, key: Any, answers: Any, given: dict[str, Any]) -> e.Operation:
    """Before the patient leaves: the sign-out checks, and the operation record, which never changes after."""
    o = get(ctx, key, lock=True)
    if o.status != e.IN_THEATRE:
        raise Refused("not_in_theatre")
    record = {"anaesthesia": rules.choice(given.get("anaesthesia"), "anaesthesia", e.ANAESTHESIA,
                                          "invalid_anaesthesia"),
              "performed": rules.text(given.get("performed"), "performed", 300, needed=True),
              "findings": rules.text(given.get("findings"), "findings", 4000, needed=True),
              "complications": rules.text(given.get("complications"), "complications", 2000),
              "blood_loss_ml": rules.blood_loss(given.get("blood_loss_ml")),
              "specimens": rules.text(given.get("specimens"), "specimens", 500),
              "implants": rules.text(given.get("implants"), "implants", 500),
              "written_by": str(ctx.actor.id)}
    _check(ctx, o, "sign_out", answers)
    o.record, o.status, o.finished_at = record, e.FINISHED, now()
    store().operations.save(o)
    health().looked(ctx, o.patient_id, "changed", f"operation {o.number} finished")
    ctx.emit(Finished(operation=o.id, container=o.container_id, patient=o.patient_id, visit=o.visit_id))
    ctx.changed("theatre.operation", resource=o.id)
    return o


def addendum(ctx: Context, key: Any, note: Any) -> e.Operation:
    o = get(ctx, key, lock=True)
    if o.status != e.FINISHED:
        raise Refused("operation_not_finished")
    o.addenda = [*o.addenda, {"note": rules.text(note, "note", 2000, needed=True), "by": str(ctx.actor.id),
                              "at": now().isoformat()}]
    store().operations.save(o)
    health().looked(ctx, o.patient_id, "changed", f"addendum to operation {o.number}")
    ctx.changed("theatre.operation", resource=o.id)
    return o


def show(ctx: Context, key: Any) -> e.Operation:
    o = get(ctx, key)
    health().looked(ctx, o.patient_id, "viewed", f"operation {o.number}")
    return o


def _day(ctx: Context, day: date | None) -> tuple[datetime, datetime]:
    tz = zone(ctx)
    start = datetime.combine(day or now().astimezone(tz).date(), time.min, tz)
    return start, start + timedelta(days=1)


def day_list(ctx: Context, day: date | None, theatre: Any) -> list[e.Operation]:
    """A day's list, in each theatre by time, emergencies first."""
    r = room(ctx, theatre) if theatre else None
    start, end = _day(ctx, day)
    found = store().operations.between(ctx.container.id, start, end, room=r.id if r else None)
    order = {u: i for i, u in enumerate(reversed(e.URGENCIES))}
    return sorted(found, key=lambda o: (str(o.room_id), order[o.urgency], o.scheduled_at))


def names(ctx: Context, operations: list[e.Operation]) -> dict[Any, str]:
    out = {}
    for o in operations:
        if o.patient_id not in out:
            out[o.patient_id] = (health().patient(ctx.container.id, o.patient_id) or {}).get("name", "")
    return out


def figures(ctx: Context, first: date | None, last: date | None) -> dict[str, Any]:
    tz = zone(ctx)
    last = last or now().astimezone(tz).date()
    first = first or last - timedelta(days=29)
    if last < first or (last - first).days > 366:
        raise Rejected("last", "invalid_theatre_period")
    start, end = datetime.combine(first, time.min, tz), datetime.combine(last + timedelta(days=1), time.min, tz)
    found = store().operations.between(ctx.container.id, start, end)
    done = [o for o in found if o.status == e.FINISHED]
    took = [(o.finished_at - o.started_at).total_seconds() / 60 for o in done if o.started_at and o.finished_at]
    elective = [o for o in done if o.urgency == "elective" and o.started_at]
    on_time = [o for o in elective if o.started_at <= o.scheduled_at + timedelta(minutes=15)]
    return {"first": first, "last": last, "booked": len(found), "finished": len(done),
            "cancelled": sum(1 for o in found if o.status == e.CANCELLED),
            "by_urgency": {u: sum(1 for o in done if o.urgency == u) for u in e.URGENCIES},
            "average_minutes": round(sum(took) / len(took)) if took else None,
            "started_on_time": round(100 * len(on_time) / len(elective), 1) if elective else None}


def of_patient(ctx: Context, patient: Any) -> list[e.Operation]:
    pid = as_uuid(patient, "patient")
    if pid is None or health().patient(ctx.container.id, pid) is None:
        raise Refused("no_such_patient")
    health().looked(ctx, pid, "viewed", "operations")
    return [o for o in store().operations.of_patient(pid) if o.container_id == ctx.container.id]


def mine(ctx: Context) -> list[e.Operation]:
    out = []
    for pid in health().of_person(ctx.container.id, ctx.actor.id):
        out.extend(o for o in store().operations.of_patient(pid) if o.status != e.CANCELLED)
    return out
