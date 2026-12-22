"""A person's data in positions: where they are named as a successor."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    out = []
    for s in store().successors.of_person(person):
        p = store().positions.get(s.position_id)
        out.append({"place": str(p.container_id) if p else "", "position": str(s.position_id),
                    "readiness": s.readiness, "note": s.note})
    return {"named_successor_for": out}


def erase(ctx: Context, person: UUID) -> int:
    found = store().successors.of_person(person)
    for s in found:
        store().successors.remove(s.id)
    return len(found)
