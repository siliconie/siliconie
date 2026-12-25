"""Writing prescriptions at a visit and handing them out. A prescription is written by the clinician seeing the
patient, checked against the allergies on their record; one that matches needs a reason to go ahead. The pharmacy
hands it out in one go or in parts, never more than was prescribed; what comes from stock is taken out of it."""
from __future__ import annotations

from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused
from .events import Dispensed, Issued
from .ports import as_uuid, health, now, stock, store

OPEN_VISIT = ("waiting", "triaged", "seeing")


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Prescription:
    pid = as_uuid(key, "id")
    p = (store().prescriptions.locked(pid) if lock else store().prescriptions.get(pid)) if pid else None
    if p is None or p.container_id != ctx.container.id:
        raise Refused("no_such_prescription")
    return p


def write(ctx: Context, visit: Any, items: Any, *, override: Any = "", note: Any = "") -> e.Prescription:
    place = ctx.container.id
    vid = as_uuid(visit, "visit")
    v = health().visit(place, vid) if vid else None
    if v is None:
        raise Refused("no_such_visit")
    if v["status"] != "seeing" or v["clinician"] != ctx.actor.id:
        raise Refused("not_your_visit")
    made = rules.items(items)
    clash = rules.allergic([x["medicine"] for x in made], health().allergies(place, v["patient"]))
    why = rules.text(override, "override", 500)
    if clash and not why:
        raise Refused("allergy_on_record")
    at = now()
    p = e.Prescription(id=new_id(), container_id=place, number="", visit_id=v["id"], patient_id=v["patient"],
                       prescriber_id=ctx.actor.id, items=made, allergy_override=why if clash else "",
                       note=rules.text(note, "note", 1000), created_at=at)
    p.number = f"RX-{at.year}-{store().prescriptions.next_number(place, at.year):05d}"
    store().prescriptions.add(p)
    health().looked(ctx, p.patient_id, "changed", f"prescription {p.number}")
    ctx.emit(Issued(prescription=p.id, container=place, patient=p.patient_id))
    ctx.changed("prescribing.prescription", resource=p.id)
    return p


def clashes(ctx: Context, visit: Any, medicines: list[str]) -> list[str]:
    """Which allergies on the patient's record the medicines match, before writing."""
    vid = as_uuid(visit, "visit")
    v = health().visit(ctx.container.id, vid) if vid else None
    if v is None:
        raise Refused("no_such_visit")
    return rules.allergic([str(m) for m in medicines], health().allergies(ctx.container.id, v["patient"]))


def waiting(ctx: Context) -> list[e.Prescription]:
    return store().prescriptions.of_place(ctx.container.id, [e.ISSUED, e.PART])


def dispense(ctx: Context, key: Any, given: Any) -> e.Prescription:
    p = get(ctx, key, lock=True)
    if p.status not in (e.ISSUED, e.PART):
        raise Refused(f"prescription_{p.status}")
    picked = rules.lines(given, p.items)
    seq = len(p.dispensings) + 1
    taking = [{"variant": p.items[x["item"]]["variant"], "quantity": str(x["quantity"])}
              for x in picked if p.items[x["item"]]["variant"]]
    if taking:
        where = stock()
        if where is None:
            raise Refused("no_pharmacy_stock")
        where.take(ctx, f"prescribing:{p.id}:{seq}", taking)
    for x in picked:
        p.items[x["item"]]["dispensed"] = round(p.items[x["item"]]["dispensed"] + x["quantity"], 3)
    p.dispensings = [*p.dispensings, {"by": str(ctx.actor.id), "at": now().isoformat(), "lines": picked}]
    complete = all(i["dispensed"] >= i["quantity"] - 1e-9 for i in p.items)
    p.status = e.DISPENSED if complete else e.PART
    store().prescriptions.save(p)
    health().looked(ctx, p.patient_id, "changed", f"dispensed {p.number}")
    ctx.emit(Dispensed(prescription=p.id, container=p.container_id, patient=p.patient_id, complete=complete))
    ctx.changed("prescribing.prescription", resource=p.id)
    return p


def cancel(ctx: Context, key: Any, reason: Any) -> e.Prescription:
    p = get(ctx, key, lock=True)
    if p.status != e.ISSUED:
        raise Refused("prescription_handed_out" if p.status == e.PART else f"prescription_{p.status}")
    p.reason = rules.text(reason, "reason", 500, needed=True)
    p.status, p.cancelled_at = e.CANCELLED, now()
    store().prescriptions.save(p)
    ctx.changed("prescribing.prescription", resource=p.id)
    return p


def show(ctx: Context, key: Any) -> e.Prescription:
    p = get(ctx, key)
    health().looked(ctx, p.patient_id, "viewed", f"prescription {p.number}")
    return p


def of_patient(ctx: Context, patient: Any) -> list[e.Prescription]:
    pid = as_uuid(patient, "patient")
    found = [p for p in store().prescriptions.of_patient(pid) if p.container_id == ctx.container.id] if pid else []
    if pid is not None:
        health().looked(ctx, pid, "viewed", "prescriptions")
    return found


def mine(ctx: Context) -> list[e.Prescription]:
    out = []
    for pid in health().of_person(ctx.container.id, ctx.actor.id):
        out.extend(p for p in store().prescriptions.of_patient(pid) if p.status != e.CANCELLED)
    return out
