"""For packages built on academics (enrolment, registers, gradebook):

    from siliconie.academics.interface import api as academics

    academics.period(id)                    # a year or term, or none
    academics.current(place, day)           # {"year", "term"}: the open ones that hold the day
    academics.programme(id)                 # a programme, or none
    academics.class_of(id)                  # a class, or none
    academics.classes(place, period=..., programme=..., stage=...)
    academics.subjects_of(class_id)         # its subjects with their teachers
    academics.teaches(person, class_id, subject=None)   # leads the class, or teaches it (that subject)
    academics.curriculum(programme, stage)  # the subjects a stage takes

They say what they still hold through the ``academics.uses`` contract.
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from ..application import periods
from ..application.ports import Uses, store
from ..interface import shapes

__all__ = ["Uses", "class_of", "programme", "classes", "current", "curriculum", "period", "subjects_of", "teaches"]


def period(key: UUID) -> dict[str, Any] | None:
    p = store().periods.get(key)
    return {**shapes.period(p), "container": p.container_id} if p else None


def current(place: UUID, day: date) -> dict[str, dict[str, Any] | None]:
    found = periods.current(place, day)
    return {k: shapes.period(v) if v else None for k, v in found.items()}


def programme(key: UUID) -> dict[str, Any] | None:
    p = store().programmes.get(UUID(str(key)))
    return {**shapes.programme(p), "container": p.container_id} if p else None


def class_of(key: UUID) -> dict[str, Any] | None:
    c = store().classes.get(key)
    return {**shapes.classes([c])[0], "container": c.container_id} if c else None


def classes(place: UUID, *, period: UUID | None = None, programme: UUID | None = None,
            stage: int | None = None) -> list[dict[str, Any]]:
    return shapes.classes(store().classes.of(place, period=period, programme=programme, stage=stage))


def subjects_of(class_id: UUID) -> list[dict[str, Any]]:
    return shapes.teachings(store().teachings.of(class_id))


def teaches(person: UUID, class_id: UUID, subject: UUID | None = None) -> bool:
    person, class_id = UUID(str(person)), UUID(str(class_id))
    subject = UUID(str(subject)) if subject is not None else None
    c = store().classes.get(class_id)
    if c is None:
        return False
    if subject is None and c.teacher_id == person:
        return True
    return any(t.teacher_id == person and (subject is None or t.subject_id == subject)
               for t in store().teachings.of(class_id))


def curriculum(programme: UUID, stage: int) -> list[dict[str, Any]]:
    entries = store().entries.of(programme, stage)
    subjects = {s.id: s for s in store().subjects.many({x.subject_id for x in entries})}
    return [{"subject": x.subject_id, "code": subjects[x.subject_id].code, "name": subjects[x.subject_id].name,
             "required": x.required, "credits": x.credits, "prerequisites": x.prerequisites}
            for x in entries if x.subject_id in subjects]
