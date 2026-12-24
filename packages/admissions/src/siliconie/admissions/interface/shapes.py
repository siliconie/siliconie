"""How intakes and applications are shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.academics.interface import api as academics

from ..application import intakes
from ..application.ports import store
from ..domain import entities as e

PRIVATE = ("note", "score")


def intake(i: e.Intake, today: Any = None) -> dict[str, Any]:
    p = academics.programme(i.programme_id)
    period = academics.period(i.period_id)
    counts = {s: store().applications.counted(i.id, [s]) for s in e.STATUSES}
    taken = sum(counts[s] for s in e.HOLDING)
    out = {"id": i.id, "name": i.name, "programme": i.programme_id, "programme_name": p["name"] if p else "",
           "stage": i.stage, "stage_name": f"{p['stage_label']} {i.stage}".strip() if p else str(i.stage),
           "period": i.period_id, "period_name": period["name"] if period else "", "opens_on": i.opens_on,
           "closes_on": i.closes_on, "seats": i.seats, "seats_left": max(0, i.seats - taken) if i.seats else None,
           "requirements": i.requirements, "status": i.status, "counts": counts}
    if today is not None:
        out["taking"] = intakes.taking(i, today)
    return out


def public_intake(i: e.Intake, today: Any) -> dict[str, Any]:
    full = intake(i, today)
    return {k: v for k, v in full.items() if k != "counts"}


def application(a: e.Application, *, staff: bool) -> dict[str, Any]:
    i = store().intakes.get(a.intake_id)
    out = {"id": a.id, "number": a.number, "intake": a.intake_id, "intake_name": i.name if i else "",
           "name": a.name, "for_self": a.person_id is not None, "date_of_birth": a.date_of_birth, "sex": a.sex,
           "email": a.email, "phone": a.phone, "previous_school": a.previous_school,
           "guardian_name": a.guardian_name, "guardian_relation": a.guardian_relation,
           "guardian_phone": a.guardian_phone, "guardian_email": a.guardian_email, "statement": a.statement,
           "status": a.status, "reason": a.reason, "offer_expires_on": a.offer_expires_on,
           "submitted_at": a.submitted_at, "decided_at": a.decided_at}
    if staff:
        out.update({"score": a.score, "note": a.note, "applied_by": a.applied_by, "person": a.person_id})
    return out
