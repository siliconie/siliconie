"""How registers are shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.academics.interface import api as academics
from siliconie.enrolment.interface import api as enrolment
from siliconie.identity.interface import api as identity

from ..application.ports import store
from ..domain import entities as e


def register(r: e.Register) -> dict[str, Any]:
    c = academics.class_of(r.class_id)
    subject = next((s for s in academics.subjects_of(r.class_id) if s["subject"] == r.subject_id), None)
    marks = store().marks.of(r.id)
    people = {s["id"]: s for s in enrolment.in_class(r.class_id)}
    who = identity.actors([r.taken_by]).get(r.taken_by) if r.taken_by else None
    rows = []
    for m in marks:
        s = people.get(m.student_id) or enrolment.student(m.student_id) or {"name": "", "number": ""}
        rows.append({"student": m.student_id, "name": s["name"], "number": s["number"], "status": m.status,
                     "minutes_late": m.minutes_late, "note": m.note})
    rows.sort(key=lambda x: x["name"].casefold())
    return {"id": r.id, "class": r.class_id, "class_name": c["name"] if c else "", "day": r.day,
            "subject": r.subject_id, "subject_name": subject["name"] if subject else "",
            "taken_by_name": who.display_name if who else "", "taken_at": r.taken_at, "changed_at": r.changed_at,
            "marks": rows}


def brief(r: e.Register) -> dict[str, Any]:
    marks = store().marks.of(r.id)
    return {"id": r.id, "day": r.day, "subject": r.subject_id, "taken_at": r.taken_at,
            "absent": sum(1 for m in marks if m.status == e.ABSENT), "late": sum(1 for m in marks if m.status == e.LATE),
            "students": len(marks)}
