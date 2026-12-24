"""Results: a student's percentage in each subject over a class's assessments, by weight, graded by the place's
scale; and their average and place in the class."""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.academics.interface import api as academics
from siliconie.enrolment.interface import api as enrolment

from ..domain import entities as e
from ..domain import rules
from .marking import scale_of
from .ports import store


def class_results(place: UUID, class_id: UUID, *, period: UUID | None = None,
                  published_only: bool = False) -> dict[str, Any]:
    """Every student's result in every subject, with averages and places."""
    found = store().assessments.of_class(class_id, period=period, published=published_only)
    scores = store().scores.of_assessments({a.id for a in found})
    by_key = {(s.assessment_id, s.student_id): s for s in scores}
    students = enrolment.in_class(class_id)
    subjects = academics.subjects_of(class_id)
    scale = scale_of(place)
    table: dict[UUID, dict[UUID, Decimal | None]] = {s["id"]: {} for s in students}
    for sub in subjects:
        mine = [a for a in found if a.subject_id == sub["subject"]]
        for st in students:
            parts = []
            for a in mine:
                got = by_key.get((a.id, st["id"]))
                if got is not None and got.marks is not None:
                    parts.append((got.marks, a.out_of, a.weight))
                elif got is not None and got.absent:
                    parts.append((Decimal(0), a.out_of, a.weight))
            table[st["id"]][sub["subject"]] = rules.percent(parts)
    averages = {}
    for sid, row in table.items():
        got = [v for v in row.values() if v is not None]
        averages[sid] = (sum(got, Decimal(0)) / len(got)).quantize(Decimal("0.1")) if got else None
    places = rules.ranked(averages)
    subject_places = {sub["subject"]: rules.ranked({sid: table[sid][sub["subject"]] for sid in table})
                      for sub in subjects}
    rows = []
    for st in students:
        cells = []
        for sub in subjects:
            p = table[st["id"]][sub["subject"]]
            cells.append({"subject": sub["subject"], "code": sub["code"], "name": sub["name"],
                          "teacher_name": sub["teacher_name"], "percent": p, **rules.graded(p, scale),
                          "place": subject_places[sub["subject"]][st["id"]]})
        points = [c["points"] for c in cells if c["points"] is not None]
        rows.append({"student": st["id"], "name": st["name"], "number": st["number"], "subjects": cells,
                     "average": averages[st["id"]], **{f"average_{k}": v for k, v in rules.graded(
                         averages[st["id"]], scale).items()},
                     "points": sum(points, Decimal(0)) if points else None, "place": places[st["id"]],
                     "out_of": len(students)})
    rows.sort(key=lambda r: (r["place"] is None, r["place"] or 0, r["name"].casefold()))
    means = {}
    for sub in subjects:
        got = [table[sid][sub["subject"]] for sid in table if table[sid][sub["subject"]] is not None]
        means[sub["subject"]] = (sum(got, Decimal(0)) / len(got)).quantize(Decimal("0.1")) if got else None
    return {"class": class_id, "assessments": len(found), "students": rows,
            "subjects": [{"subject": s["subject"], "code": s["code"], "name": s["name"], "mean": means[s["subject"]],
                          **rules.graded(means[s["subject"]], scale)} for s in subjects]}


def report_card(place: UUID, class_id: UUID, student: UUID, *, period: UUID | None = None,
                published_only: bool = False) -> dict[str, Any] | None:
    whole = class_results(place, class_id, period=period, published_only=published_only)
    row = next((r for r in whole["students"] if r["student"] == student), None)
    if row is None:
        return None
    found = store().assessments.of_class(class_id, period=period, published=published_only)
    scores = {s.assessment_id: s for s in store().scores.of_assessments({a.id for a in found})
              if s.student_id == student}
    c = academics.class_of(class_id)
    return {**row, "class_name": c["name"] if c else "", "assessments": [
        {"id": a.id, "name": a.name, "kind": a.kind, "subject": a.subject_id, "out_of": a.out_of,
         "weight": a.weight, "held_on": a.held_on, "marks": scores[a.id].marks if a.id in scores else None,
         "absent": scores[a.id].absent if a.id in scores else False,
         "comment": scores[a.id].comment if a.id in scores else ""} for a in found if a.status == e.PUBLISHED
        or not published_only]}
