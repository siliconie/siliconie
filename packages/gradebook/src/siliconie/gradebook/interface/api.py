"""For packages that bring marks into the gradebook (marking):

    from siliconie.gradebook.interface import api as gradebook

    gradebook.assessment(place, id)      # an assessment with its class and out-of, or none
    gradebook.students(place, id)        # who sits it: [{"id", "number", "name"}]
    gradebook.mark(ctx, id, rows)        # set marks as the subject's teacher: [{"student", "marks", "absent"}]
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.enrolment.interface import api as enrolment
from siliconie.kernel import Context

from ..application import marking
from ..application.ports import store
from ..domain import entities as e
from ..domain.errors import Refused, Rejected


class Unavailable(Exception):
    """The gradebook won't take these marks: not the subject's teacher, already published, or not in the class."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def assessment(place: UUID, key: UUID) -> dict[str, Any] | None:
    a = store().assessments.get(key)
    if a is None or a.container_id != place:
        return None
    return {"id": a.id, "name": a.name, "class_id": a.class_id, "subject": a.subject_id, "out_of": a.out_of,
            "published": a.status == e.PUBLISHED}


def students(place: UUID, key: UUID) -> list[dict[str, Any]]:
    a = assessment(place, key)
    return [{"id": s["id"], "number": s["number"], "name": s["name"]} for s in enrolment.in_class(a["class_id"])] \
        if a else []


def mark(ctx: Context, key: UUID, rows: list[dict[str, Any]]) -> None:
    try:
        marking.mark(ctx, key, rows, as_staff=False)
    except (Refused, Rejected) as exc:
        raise Unavailable(getattr(exc, "code", "refused")) from None
