"""For other packages, such as appraisals: a person's goals and how far they got.

    from siliconie.goals.interface import api as goals

    goals.of_person(place, person, start, end)   # agreed goals due in a period, with progress and status
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e


def of_person(place: UUID, person: UUID, start: date, end: date) -> list[dict[str, Any]]:
    out = []
    for g in store().goals.of_person(place, person):
        if g.status in (e.DRAFT, e.PROPOSED, e.DROPPED):
            continue
        if g.due_on is not None and not start <= g.due_on <= end:
            continue
        out.append({"id": g.id, "title": g.title, "status": g.status, "progress": g.progress, "due_on": g.due_on,
                    "weight": g.weight})
    return out
