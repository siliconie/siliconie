"""How scales and assessments are shown in answers."""
from __future__ import annotations

from typing import Any

from siliconie.academics.interface import api as academics
from siliconie.enrolment.interface import api as enrolment

from ..application.ports import store
from ..domain import entities as e


def scale(s: e.Scale) -> dict[str, Any]:
    return {"id": s.id, "name": s.name, "bands": s.bands, "default": s.default}


def assessment(a: e.Assessment, *, with_marks: bool = False) -> dict[str, Any]:
    subject = next((s for s in academics.subjects_of(a.class_id) if s["subject"] == a.subject_id), None)
    scores = store().scores.of(a.id)
    out = {"id": a.id, "class": a.class_id, "subject": a.subject_id, "subject_name": subject["name"] if subject
           else "", "name": a.name, "kind": a.kind, "out_of": a.out_of, "weight": a.weight, "period": a.period_id,
           "held_on": a.held_on, "status": a.status, "published_at": a.published_at,
           "marked": sum(1 for s in scores if s.marks is not None or s.absent)}
    if with_marks:
        got = {s.student_id: s for s in scores}
        out["marks"] = [{"student": st["id"], "name": st["name"], "number": st["number"],
                         "marks": got[st["id"]].marks if st["id"] in got else None,
                         "absent": got[st["id"]].absent if st["id"] in got else False,
                         "comment": got[st["id"]].comment if st["id"] in got else ""}
                        for st in enrolment.in_class(a.class_id)]
    return out
