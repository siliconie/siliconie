"""A person's data in enrolment: the student records about them, and where they are named as a guardian."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"students": [{"place": str(x.container_id), "number": x.number, "name": x.name, "email": x.email,
                          "phone": x.phone, "date_of_birth": str(x.date_of_birth or "")}
                         for x in s.students.of_person(person)],
            "guardian_of": [{"student": str(g.student_id), "name": g.name, "relation": g.relation, "phone": g.phone,
                             "email": g.email} for g in s.guardians.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Their account is unlinked and their own contact details go; the place keeps its student records."""
    n = 0
    for x in store().students.of_person(person):
        x.person_id, x.email, x.phone = None, "", ""
        store().students.save(x)
        n += 1
    for g in store().guardians.of_person(person):
        g.person_id, g.email, g.phone = None, "", ""
        store().guardians.save(g)
        n += 1
    return n
