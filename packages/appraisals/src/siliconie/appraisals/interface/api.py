"""For other packages, such as compensation: how people were rated.

    from siliconie.appraisals.interface import api as appraisals

    appraisals.ratings(place, person)   # sent manager reviews' ratings, newest first, with their cycle
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e


def ratings(place: UUID, person: UUID) -> list[dict[str, Any]]:
    out = []
    for r in store().reviews.about(place, person):
        if r.kind == e.MANAGER and r.status == e.SUBMITTED and r.rating is not None:
            c = store().cycles.get(r.cycle_id)
            out.append({"cycle": r.cycle_id, "name": c.name if c else "", "end_on": c.end_on if c else None,
                        "rating": r.rating, "scale": c.scale if c else 5})
    return out
