"""A person's data in pipelines: the cards they made or look after, and the moves they made."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"cards": [{"place": str(c.container_id), "title": c.title, "status": c.status,
                       "amount": str(c.amount or ""), "note": c.note, "looks_after": c.owner_id == person}
                      for c in store().cards.of_person(person)],
            "moves_made": len(store().moves.by(person))}


def erase(ctx: Context, person: UUID) -> int:
    """The place keeps its cards and their history, without the person named in them."""
    found = store().cards.of_person(person)
    for c in found:
        c.owner_id = None if c.owner_id == person else c.owner_id
        c.created_by = None if c.created_by == person else c.created_by
        store().cards.save(c)
    moves = store().moves.by(person)
    for m in moves:
        m.by = None
        store().moves.save(m)
    return len(found) + len(moves)
