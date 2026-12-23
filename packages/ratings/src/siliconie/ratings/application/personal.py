"""A person's data in ratings: what they rated."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"ratings": [{"place": str(r.container_id), "type": r.type, "subject": r.subject_id, "score": r.score,
                         "criteria": r.criteria, "text": r.text,
                         "at": r.created_at.isoformat() if r.created_at else None}
                        for r in store().ratings.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    found = store().ratings.everywhere(person)
    for r in found:
        store().ratings.delete(r.id)
    return len(found)
