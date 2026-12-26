"""A visit's life: reception starts it and it waits in the queue; a nurse records vital signs (triage) and its
priority; a clinician calls it, writes notes and diagnoses and discharges it. Closed notes are kept as written:
corrections go in an addendum. Every look at a visit is logged on the patient's record."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Closed, Started
from .ports import as_uuid, bookings, now, patients, store


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Visit:
    vid = as_uuid(key, "id")
    v = (store().visits.locked(vid) if lock else store().visits.get(vid)) if vid else None
    if v is None or v.container_id != ctx.container.id:
        raise Refused("no_such_visit")
    return v


def _open(ctx: Context, key: Any) -> e.Visit:
    v = get(ctx, key, lock=True)
    if v.status not in e.OPEN:
        raise Refused(f"visit_{v.status}")
    return v


def _booked(ctx: Context, pid: Any, key: Any) -> tuple[Any, Any]:
    """The booking a visit starts from, and the patient it is for when none was given."""
    bid = as_uuid(key, "booking")
    if bid is None:
        return pid, None
    diary = bookings()
    if diary is None:  # no bookings package: the id is only noted
        return pid, bid
    b = diary.booking(ctx.container.id, bid)
    if b is None:
        raise Rejected("booking", "unknown_booking")
    person = b["person"]
    if pid is None:
        found = patients().of_person(ctx.container.id, person) if person else []
        if len(found) != 1:
            raise Rejected("patient", "patient_needed")
        pid = found[0]
    elif person and patients().person_of(ctx.container.id, pid) not in (None, person):
        raise Rejected("booking", "booking_for_someone_else")
    return pid, bid


def start(ctx: Context, patient: Any, given: dict[str, Any]) -> e.Visit:
    place = ctx.container.id
    pid, booked = _booked(ctx, as_uuid(patient, "patient"), given.get("booking"))
    if pid is None or not patients().exists(place, pid):
        raise Refused("no_such_patient")
    if any(x.status in e.OPEN for x in store().visits.of_patient(pid)):
        raise Refused("visit_already_open")
    at = now()
    v = e.Visit(id=new_id(), container_id=place, number="", patient_id=pid,
                kind=rules.choice(given.get("kind"), "kind", e.KINDS, "invalid_visit_kind", "outpatient"),
                priority=rules.choice(given.get("priority"), "priority", e.PRIORITIES, "invalid_visit_priority",
                                      "standard"),
                complaint=rules.text(given.get("complaint"), "complaint", 500),
                booking_id=booked, arrived_at=at, started_by=ctx.actor.id)
    if v.kind == "emergency":
        v.priority = "emergency"
    v.number = f"V-{at.year}-{store().visits.next_number(place, at.year):05d}"
    store().visits.add(v)
    if booked is not None and (diary := bookings()) is not None:
        diary.arrive(ctx, booked)  # refuses a booking not confirmed or not today, and nothing is kept
    ctx.emit(Started(visit=v.id, container=place, patient=pid))
    ctx.changed("visits.visit", resource=v.id)
    return v


def queue(ctx: Context) -> list[e.Visit]:
    waiting = store().visits.of_place(ctx.container.id, [e.WAITING, e.TRIAGED])
    return sorted(waiting, key=rules.queue_key)


def triage(ctx: Context, key: Any, vitals: Any, priority: Any = None) -> e.Visit:
    v = _open(ctx, key)
    v.vitals = {**v.vitals, **rules.vitals(vitals)}
    v.flags = rules.flags(v.vitals)
    if priority:
        v.priority = rules.choice(priority, "priority", e.PRIORITIES, "invalid_visit_priority")
    v.triaged_by, v.triaged_at = ctx.actor.id, now()
    if v.status == e.WAITING:
        v.status = e.TRIAGED
    store().visits.save(v)
    patients().looked(ctx, v.patient_id, "changed", f"vital signs on {v.number}")
    ctx.changed("visits.visit", resource=v.id)
    return v


def call(ctx: Context, key: Any) -> e.Visit:
    """A clinician takes the patient in."""
    v = _open(ctx, key)
    if v.status == e.SEEING and v.clinician_id != ctx.actor.id:
        raise Refused("visit_with_another_clinician")
    v.status, v.clinician_id = e.SEEING, ctx.actor.id
    v.seen_at = v.seen_at or now()
    store().visits.save(v)
    ctx.changed("visits.visit", resource=v.id)
    return v


def _mine(ctx: Context, key: Any) -> e.Visit:
    v = _open(ctx, key)
    if v.status != e.SEEING:
        raise Refused("visit_not_called")
    if v.clinician_id != ctx.actor.id:
        raise Refused("visit_with_another_clinician")
    return v


def write(ctx: Context, key: Any, given: dict[str, Any]) -> e.Visit:
    v = _mine(ctx, key)
    for name, most in (("complaint", 500), ("history", 10_000), ("examination", 10_000), ("plan", 10_000)):
        if name in given:
            setattr(v, name, rules.text(given[name], name, most))
    if "diagnoses" in given:
        v.diagnoses = rules.diagnoses(given["diagnoses"])
    store().visits.save(v)
    patients().looked(ctx, v.patient_id, "changed", f"notes on {v.number}")
    ctx.changed("visits.visit", resource=v.id)
    return v


def close(ctx: Context, key: Any, outcome: Any, note: Any = "") -> e.Visit:
    v = _mine(ctx, key)
    v.outcome = rules.choice(outcome, "outcome", e.OUTCOMES, "invalid_visit_outcome")
    if not v.diagnoses and v.outcome != "left":
        raise Rejected("diagnoses", "diagnosis_needed")
    v.outcome_note = rules.text(note, "note", 1000)
    v.status, v.closed_at = e.CLOSED, now()
    store().visits.save(v)
    patients().looked(ctx, v.patient_id, "changed", f"closed {v.number}")
    ctx.emit(Closed(visit=v.id, container=v.container_id, patient=v.patient_id, outcome=v.outcome))
    ctx.changed("visits.visit", resource=v.id)
    return v


def addendum(ctx: Context, key: Any, text: Any) -> e.Visit:
    v = get(ctx, key, lock=True)
    if v.status != e.CLOSED:
        raise Refused("visit_not_closed")
    v.addenda = [*v.addenda, {"by": str(ctx.actor.id), "at": now().isoformat(),
                              "text": rules.text(text, "text", 5000, needed=True)}]
    store().visits.save(v)
    patients().looked(ctx, v.patient_id, "changed", f"addendum on {v.number}")
    ctx.changed("visits.visit", resource=v.id)
    return v


def cancel(ctx: Context, key: Any, reason: Any) -> e.Visit:
    v = _open(ctx, key)
    if v.status == e.SEEING:
        raise Refused("visit_seeing")
    v.reason = rules.text(reason, "reason", 500, needed=True)
    v.status, v.closed_at = e.CANCELLED, now()
    store().visits.save(v)
    ctx.changed("visits.visit", resource=v.id)
    return v


def show(ctx: Context, key: Any) -> e.Visit:
    v = get(ctx, key)
    patients().looked(ctx, v.patient_id, "viewed", f"visit {v.number}")
    return v


def history(ctx: Context, patient: Any) -> list[e.Visit]:
    pid = as_uuid(patient, "patient")
    if pid is None or not patients().exists(ctx.container.id, pid):
        raise Refused("no_such_patient")
    patients().looked(ctx, pid, "viewed", "visit history")
    return [v for v in store().visits.of_patient(pid) if v.container_id == ctx.container.id]


def mine(ctx: Context) -> list[e.Visit]:
    """The asking person's own closed visits at this place, when their patient record is linked to them."""
    out = []
    for pid in patients().of_person(ctx.container.id, ctx.actor.id):
        out.extend(v for v in store().visits.of_patient(pid) if v.status == e.CLOSED)
    return out
