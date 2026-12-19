"""A person's data in approvals: what they asked for and what they decided."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {
        "asked": [{"place": str(r.container_id), "title": r.title, "status": r.status, "note": r.note,
                   "at": r.created_at.isoformat() if r.created_at else None} for r in s.requests.of_person(person)],
        "decided": [{"place": str(d.container_id), "request": str(d.request_id), "answer": d.answer, "note": d.note,
                     "at": d.created_at.isoformat() if d.created_at else None} for d in s.decisions.of_person(person)],
    }


def erase(ctx: Context, person: UUID) -> int:
    """What they wrote goes. That someone agreed stays, under an id that no longer has a name: places answer for
    what was approved."""
    return store().decisions.forget_notes(person)
