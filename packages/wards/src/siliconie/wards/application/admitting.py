"""Wards and beds, admissions from a visit, moves, ward rounds, discharge, bed charges and the census."""
from __future__ import annotations

from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Admitted, Discharged
from .ports import as_uuid, health, now, store, zone


def set_ward(ctx: Context, key: Any, given: dict[str, Any]) -> e.Ward:
    wid = as_uuid(key, "id")
    if wid is None:
        w = e.Ward(id=new_id(), container_id=ctx.container.id, name="")
    else:
        w = ward(ctx, wid)
    if "name" in given or wid is None:
        w.name = rules.text(given.get("name", w.name), "name", 120, needed=True)
    if "kind" in given:
        w.kind = rules.choice(given["kind"], "kind", e.KINDS, "invalid_ward_kind")
    if "sex" in given:
        w.sex = rules.choice(given["sex"], "sex", e.SEXES, "invalid_ward_sex")
    if "nightly" in given:
        w.nightly = rules.nightly(given["nightly"])
    if "currency" in given:
        w.currency = rules.text(given["currency"], "currency", 3, needed=True).upper()
    if "active" in given:
        active = bool(given["active"])
        if not active and any(b.status == e.OCCUPIED for b in store().beds.of_ward(w.id)):
            raise Refused("ward_has_patients")
        w.active = active
    (store().wards.add if wid is None else store().wards.save)(w)
    ctx.changed("wards.ward", resource=w.id)
    return w


def ward(ctx: Context, key: Any) -> e.Ward:
    wid = as_uuid(key, "ward")
    w = store().wards.get(wid) if wid else None
    if w is None or w.container_id != ctx.container.id:
        raise Refused("no_such_ward")
    return w


def add_beds(ctx: Context, ward_key: Any, labels: Any) -> list[e.Bed]:
    w = ward(ctx, ward_key)
    if not isinstance(labels, list) or not labels or len(labels) > 200:
        raise Rejected("labels", "give_bed_labels")
    taken = {b.label.lower() for b in store().beds.of_ward(w.id)}
    made = []
    for x in labels:
        label = rules.text(x, "labels", 20, needed=True)
        if label.lower() in taken:
            raise Refused("bed_label_taken")
        taken.add(label.lower())
        made.append(e.Bed(id=new_id(), container_id=w.container_id, ward_id=w.id, label=label))
    for b in made:
        store().beds.add(b)
    ctx.changed("wards.ward", resource=w.id)
    return made


def bed(ctx: Context, key: Any, *, lock: bool = False) -> e.Bed:
    bid = as_uuid(key, "bed")
    b = (store().beds.locked if lock else store().beds.get)(bid) if bid else None
    if b is None or b.container_id != ctx.container.id:
        raise Refused("no_such_bed")
    return b


def set_bed(ctx: Context, key: Any, status: Any) -> e.Bed:
    """Mark a bed free (cleaned), being cleaned, or closed. An occupied bed is freed only by a move or discharge."""
    b = bed(ctx, key, lock=True)
    s = rules.choice(status, "status", (e.FREE, e.CLEANING, e.CLOSED), "invalid_bed_status")
    if b.status == e.OCCUPIED:
        raise Refused("bed_occupied")
    b.status = s
    store().beds.save(b)
    ctx.changed("wards.bed", resource=b.id)
    return b


def _take(ctx: Context, b: e.Bed, patient: dict[str, Any]) -> e.Ward:
    w = store().wards.get(b.ward_id)
    if w is None or not w.active:
        raise Refused("ward_closed")
    if b.status != e.FREE:
        raise Refused("bed_not_free")
    if w.sex != "any" and patient.get("sex") in ("female", "male") and patient["sex"] != w.sex:
        raise Refused("wrong_ward_for_patient")
    return w


def _move(w: e.Ward, b: e.Bed, at: datetime, by: UUID, reason: str) -> dict[str, Any]:
    return {"ward": str(w.id), "bed": str(b.id), "ward_name": w.name, "bed_label": b.label, "at": at.isoformat(),
            "by": str(by), "reason": reason}


def admit(ctx: Context, visit: Any, bed_key: Any, reason: Any, consultant: Any) -> e.Admission:
    place = ctx.container.id
    vid = as_uuid(visit, "visit")
    v = health().visit(place, vid) if vid else None
    if v is None:
        raise Refused("no_such_visit")
    if v["status"] == "cancelled":
        raise Refused("visit_cancelled")
    if store().admissions.current_of_patient(place, v["patient"]) is not None:
        raise Refused("already_admitted")
    b = bed(ctx, bed_key, lock=True)
    w = _take(ctx, b, health().patient(place, v["patient"]) or {})
    at = now()
    a = e.Admission(id=new_id(), container_id=place, number="", visit_id=v["id"], patient_id=v["patient"],
                    ward_id=w.id, bed_id=b.id, reason=rules.text(reason, "reason", 300, needed=True),
                    consultant_id=as_uuid(consultant, "consultant"), moves=[_move(w, b, at, ctx.actor.id, "")],
                    admitted_by=ctx.actor.id, admitted_at=at)
    a.number = f"ADM-{at.year}-{store().admissions.next_number(place, at.year):05d}"
    store().admissions.add(a)
    b.status, b.admission_id = e.OCCUPIED, a.id
    store().beds.save(b)
    health().looked(ctx, a.patient_id, "changed", f"admission {a.number} to {w.name}, bed {b.label}")
    ctx.emit(Admitted(admission=a.id, container=place, patient=a.patient_id, visit=a.visit_id))
    ctx.changed("wards.admission", resource=a.id)
    return a


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Admission:
    aid = as_uuid(key, "id")
    a = (store().admissions.locked if lock else store().admissions.get)(aid) if aid else None
    if a is None or a.container_id != ctx.container.id:
        raise Refused("no_such_admission")
    return a


def _on_ward(a: e.Admission) -> None:
    if a.status != e.ADMITTED:
        raise Refused("not_on_the_ward")


def _leave(a: e.Admission, status: str) -> None:
    b = store().beds.locked(a.bed_id)
    if b is not None and b.admission_id == a.id:
        b.status, b.admission_id = status, None
        store().beds.save(b)


def move(ctx: Context, key: Any, bed_key: Any, reason: Any) -> e.Admission:
    a = get(ctx, key, lock=True)
    _on_ward(a)
    b = bed(ctx, bed_key, lock=True)
    if b.id == a.bed_id:
        raise Refused("same_bed")
    w = _take(ctx, b, health().patient(a.container_id, a.patient_id) or {})
    _leave(a, e.CLEANING)
    b.status, b.admission_id = e.OCCUPIED, a.id
    store().beds.save(b)
    a.moves = [*a.moves, _move(w, b, now(), ctx.actor.id, rules.text(reason, "reason", 300))]
    a.ward_id, a.bed_id = w.id, b.id
    store().admissions.save(a)
    health().looked(ctx, a.patient_id, "changed", f"admission {a.number} moved to {w.name}, bed {b.label}")
    ctx.changed("wards.admission", resource=a.id)
    return a


def add_round(ctx: Context, key: Any, note: Any, plan: Any) -> e.Round:
    a = get(ctx, key)
    _on_ward(a)
    r = e.Round(id=new_id(), container_id=a.container_id, admission_id=a.id,
                note=rules.text(note, "note", 4000, needed=True), plan=rules.text(plan, "plan", 2000),
                by=ctx.actor.id, at=now())
    store().rounds.add(r)
    health().looked(ctx, a.patient_id, "changed", f"ward round on admission {a.number}")
    ctx.changed("wards.admission", resource=a.id)
    return r


def discharge(ctx: Context, key: Any, outcome: Any, summary: Any) -> e.Admission:
    a = get(ctx, key, lock=True)
    _on_ward(a)
    a.outcome = rules.choice(outcome, "outcome", e.OUTCOMES, "invalid_discharge_outcome")
    a.summary = rules.text(summary, "summary", 4000, needed=True)
    a.status, a.discharged_by, a.discharged_at = e.DISCHARGED, ctx.actor.id, now()
    store().admissions.save(a)
    _leave(a, e.CLEANING)
    health().looked(ctx, a.patient_id, "changed", f"admission {a.number} discharged")
    ctx.emit(Discharged(admission=a.id, container=a.container_id, patient=a.patient_id, visit=a.visit_id,
                        outcome=a.outcome))
    ctx.changed("wards.admission", resource=a.id)
    return a


def cancel(ctx: Context, key: Any, reason: Any) -> e.Admission:
    """Undo an admission made in error, before any ward round. The bed is free again at once."""
    a = get(ctx, key, lock=True)
    _on_ward(a)
    if store().rounds.of_admission(a.id):
        raise Refused("admission_has_rounds")
    a.cancel_reason = rules.text(reason, "reason", 300, needed=True)
    a.status, a.discharged_by, a.discharged_at = e.CANCELLED, ctx.actor.id, now()
    store().admissions.save(a)
    _leave(a, e.FREE)
    health().looked(ctx, a.patient_id, "changed", f"admission {a.number} cancelled")
    ctx.changed("wards.admission", resource=a.id)
    return a


def show(ctx: Context, key: Any) -> tuple[e.Admission, list[e.Round]]:
    a = get(ctx, key)
    health().looked(ctx, a.patient_id, "viewed", f"admission {a.number}")
    return a, store().rounds.of_admission(a.id)


def of_patient(ctx: Context, patient: Any) -> list[e.Admission]:
    pid = as_uuid(patient, "patient")
    if pid is None or health().patient(ctx.container.id, pid) is None:
        raise Refused("no_such_patient")
    health().looked(ctx, pid, "viewed", "admissions")
    return [a for a in store().admissions.of_patient(pid) if a.container_id == ctx.container.id]


def current(ctx: Context, ward_key: Any) -> list[e.Admission]:
    w = ward(ctx, ward_key) if ward_key else None
    return store().admissions.of_place(ctx.container.id, [e.ADMITTED], ward=w.id if w else None)


def names(ctx: Context, admissions: list[e.Admission]) -> dict[UUID, str]:
    out = {}
    for a in admissions:
        if a.patient_id not in out:
            out[a.patient_id] = (health().patient(ctx.container.id, a.patient_id) or {}).get("name", "")
    return out


def charges(ctx: Context, a: e.Admission) -> dict[str, Any]:
    """The nights of the stay and what they cost, as lines a visit's bill can take."""
    wards = {str(w.id): w for w in store().wards.of(a.container_id)}
    currency = next((w.currency for w in wards.values()), "TZS")
    if a.status == e.CANCELLED:
        return {"nights": 0, "currency": currency, "lines": [], "total": "0.00"}
    nights, spans = rules.stays(a.moves, a.discharged_at or now(), zone(ctx))
    lines, total = [], Decimal("0.00")
    for wid, n in spans:
        w = wards.get(wid)
        price = w.nightly if w else Decimal("0.00")
        currency = w.currency if w else currency
        lines.append({"description": f"Bed, {w.name if w else 'ward'}", "quantity": n, "amount": str(price)})
        total += price * n
    return {"nights": nights, "currency": currency, "lines": lines, "total": str(total.quantize(rules.CENT))}


def census(ctx: Context) -> dict[str, Any]:
    place, tz = ctx.container.id, zone(ctx)
    beds = store().beds.of_place(place)
    out = []
    for w in store().wards.of(place):
        mine = [b for b in beds if b.ward_id == w.id]
        counts = {s: sum(1 for b in mine if b.status == s) for s in e.BED_STATUSES}
        usable = len(mine) - counts[e.CLOSED]
        out.append({"ward": w.id, "name": w.name, "kind": w.kind, "active": w.active, "beds": len(mine), **counts,
                    "occupancy": round(100 * counts[e.OCCUPIED] / usable, 1) if usable else None})
    start = datetime.combine(now().astimezone(tz).date(), time.min, tz)
    end = start + timedelta(days=1)
    admitted = [a for a in store().admissions.admitted_between(place, start, end) if a.status != e.CANCELLED]
    month = store().admissions.discharged_between(place, start - timedelta(days=30), end)
    stays = [max(1, rules.nights(a.admitted_at, a.discharged_at, tz)) for a in month]
    return {"wards": out, "in_beds": sum(x[e.OCCUPIED] for x in out), "admitted_today": len(admitted),
            "discharged_today": sum(1 for a in month if a.discharged_at >= start),
            "average_stay": round(sum(stays) / len(stays), 1) if stays else None}


def mine(ctx: Context) -> list[e.Admission]:
    out = []
    for pid in health().of_person(ctx.container.id, ctx.actor.id):
        out.extend(a for a in store().admissions.of_patient(pid) if a.status != e.CANCELLED)
    return out
