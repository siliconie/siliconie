"""A person's data in scoring: what they scored for others."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"scored": [{"place": str(s.container_id), "sheet": str(s.sheet_id), "status": s.status,
                        "reason": s.reason, "scores": [
                            {"entry": str(entry), "criterion": key, "points": str(m.points), "comment": m.comment}
                            for entry, given in s.marks.items() for key, m in given.items()]}
                       for s in store().scorers.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """What they wrote goes. Their points stay, under an id that no longer has a name: results stand on them."""
    rows = store().scorers.of_person(person)
    for s in rows:
        s.reason = ""
        for given in s.marks.values():
            for mark in given.values():
                mark.comment = ""
        store().scorers.save(s)
    return len(rows)
