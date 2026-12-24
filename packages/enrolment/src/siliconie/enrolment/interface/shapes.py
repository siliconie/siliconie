"""How students, enrolments and placements are shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.academics.interface import api as academics

from ..application.ports import store
from ..domain import entities as e


def student(s: e.Student) -> dict[str, Any]:
    return {"id": s.id, "number": s.number, "name": s.name, "date_of_birth": s.date_of_birth, "sex": s.sex,
            "email": s.email, "phone": s.phone, "has_account": s.person_id is not None, "active": s.active,
            "joined_on": s.joined_on, "left_on": s.left_on}


def guardian(g: e.Guardian) -> dict[str, Any]:
    return {"id": g.id, "name": g.name, "relation": g.relation, "phone": g.phone, "email": g.email,
            "has_account": g.person_id is not None, "primary": g.primary}


def placement(p: e.Placement) -> dict[str, Any]:
    c = academics.class_of(p.class_id)
    return {"id": p.id, "class": p.class_id, "class_name": c["name"] if c else "", "period": p.period_id,
            "period_name": c["period_name"] if c else "", "status": p.status, "placed_on": p.placed_on,
            "ended_on": p.ended_on}


def enrolment(x: e.Enrolment) -> dict[str, Any]:
    p = academics.programme(x.programme_id)
    return {"id": x.id, "programme": x.programme_id, "programme_name": p["name"] if p else "", "stage": x.stage,
            "stage_name": f"{p['stage_label']} {x.stage}".strip() if p else str(x.stage), "period": x.period_id,
            "status": x.status, "reason": x.reason, "started_on": x.started_on, "ended_on": x.ended_on}


def current_class(s: e.Student) -> dict[str, Any] | None:
    seats = [p for p in store().placements.of_student(s.id) if p.status == e.SITTING]
    return placement(seats[-1]) if seats else None


def row(s: e.Student) -> dict[str, Any]:
    now = current_class(s)
    return {**student(s), "class": now["class"] if now else None, "class_name": now["class_name"] if now else ""}


def full(s: e.Student, *, staff: bool = True) -> dict[str, Any]:
    out = {**student(s), "guardians": [guardian(g) for g in store().guardians.of(s.id)],
           "enrolments": [enrolment(x) for x in store().enrolments.of(s.id)],
           "classes": [placement(p) for p in store().placements.of_student(s.id)]}
    if staff:
        out["notes"] = s.notes
    return out
