"""For other packages, such as appraisals or compensation: what someone completed.

    from siliconie.training.interface import api as training

    training.completed(place, person)   # courses passed here, newest first
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e


def completed(place: UUID, person: UUID) -> list[dict[str, Any]]:
    found = [x for x in store().enrolments.of(place, person=person) if x.status == e.COMPLETED]
    titled = {c.id: c.title for c in store().courses.many({x.course_id for x in found})}
    return [{"course": x.course_id, "title": titled.get(x.course_id, ""), "score": x.score,
             "completed_at": x.completed_at, "certificate": x.certificate_id}
            for x in sorted(found, key=lambda x: x.completed_at, reverse=True)]
