"""A person's data in activities: those they made, look after or take part in."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import now, store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"activities": [{"place": str(a.container_id), "kind": a.kind, "title": a.title, "notes": a.notes,
                            "status": a.status, "due_at": str(a.due_at or ""), "outcome": a.outcome,
                            "owner": a.owner_id == person, "took_part": person in a.people}
                           for a in store().activities.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """The place keeps its record of what was done, without the person in it."""
    found = store().activities.of_person(person)
    for a in found:
        a.people = [p for p in a.people if p != person]
        a.owner_id = None if a.owner_id == person else a.owner_id
        a.created_by = None if a.created_by == person else a.created_by
        a.done_by = None if a.done_by == person else a.done_by
        a.updated_at = now()
        store().activities.save(a)
    return len(found)
