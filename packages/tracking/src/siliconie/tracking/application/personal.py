"""A person's data in tracking: the positions they reported, and the milestones they recorded. Positions are
taken away; milestones stay with the thing they belong to, without saying who recorded them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"positions": [{"subject_type": p.subject_type, "subject_id": p.subject_id, "lat": p.lat, "lng": p.lng,
                           "at": p.at.isoformat() if p.at else None} for p in store().positions.by_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    return s.positions.remove_person(person) + s.milestones.forget_person(person)
