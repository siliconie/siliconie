"""A person's data in goals: their goals and what they wrote checking in, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"goals": [{"place": str(g.container_id), "title": g.title, "description": g.description,
                       "status": g.status, "progress": str(g.progress), "due_on": str(g.due_on or "")}
                      for g in s.goals.everywhere(person)],
            "checkins": [{"goal": str(c.goal_id), "at": str(c.at), "progress": str(c.progress), "note": c.note}
                         for c in s.checkins.by_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """What they wrote checking in goes; their goals stay with the place, as its record of work agreed."""
    found = store().checkins.by_person(person)
    for c in found:
        c.note = ""
        store().checkins.save(c)
    return len(found)
