"""For packages built on enrolment (registers, gradebook):

    from siliconie.enrolment.interface import api as enrolment

    enrolment.student(id)              # a student, or none
    enrolment.in_class(class_id)       # the students sitting in a class, by name
    enrolment.sits_in(student, class_id)
    enrolment.mine(person, place)      # the students someone may see: themselves, or as a guardian
    enrolment.guardians(student)       # with their accounts, to tell
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application import students
from ..application.ports import store
from . import shapes


def student(key: UUID) -> dict[str, Any] | None:
    s = store().students.get(UUID(str(key)))
    return {**shapes.student(s), "container": s.container_id, "person": s.person_id} if s else None


def in_class(class_id: UUID) -> list[dict[str, Any]]:
    seats = store().placements.in_class(UUID(str(class_id)))
    found = store().students.many({p.student_id for p in seats})
    return sorted(({**shapes.student(s), "person": s.person_id} for s in found),
                  key=lambda r: (r["name"].casefold(), r["number"]))


def sits_in(student_id: UUID, class_id: UUID) -> bool:
    return any(p.student_id == UUID(str(student_id)) for p in store().placements.in_class(UUID(str(class_id))))


def mine(person: UUID, place: UUID) -> list[UUID]:
    return [s.id for s, _ in students.mine(person, place)]


def guardians(student_id: UUID) -> list[dict[str, Any]]:
    return [{**shapes.guardian(g), "person": g.person_id} for g in store().guardians.of(UUID(str(student_id)))]
