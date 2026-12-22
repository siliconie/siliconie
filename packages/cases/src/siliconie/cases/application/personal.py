"""A person's data in cases: those they raised, and the notes they wrote."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"cases_raised": [{"place": str(c.container_id), "number": c.number, "title": c.title,
                              "description": c.description, "status": c.status, "created_at": str(c.created_at),
                              "resolution": c.resolution}
                             for c in store().cases.of_person(person) if c.raised_by == person],
            "notes_written": [{"case": str(n.case_id), "text": n.text, "at": str(n.created_at)}
                              for n in store().notes.by(person) if n.kind == "note"]}


def erase(ctx: Context, person: UUID) -> int:
    """The place keeps its cases and notes, without the person named in them."""
    found = store().cases.of_person(person)
    for c in found:
        c.raised_by = None if c.raised_by == person else c.raised_by
        c.assignee_id = None if c.assignee_id == person else c.assignee_id
        c.created_by = None if c.created_by == person else c.created_by
        store().cases.save(c)
    notes = store().notes.by(person)
    for n in notes:
        n.author_id = None
        store().notes.save(n)
    return len(found) + len(notes)
