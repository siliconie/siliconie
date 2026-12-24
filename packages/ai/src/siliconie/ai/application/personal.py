"""A person's data in ai: their agreements and what AI wrote for them. Erasing removes the instructions and
answers; counts stay, so the place's usage still adds up."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import now, store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"consents": [{"place": str(c.container_id), "granted_at": c.granted_at.isoformat(),
                          "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None}
                         for c in store().consents.everywhere(person)],
            "drafts": [{"place": str(d.container_id), "task": d.task, "instruction": d.instruction,
                        "output": d.output, "status": d.status, "at": d.created_at.isoformat() if d.created_at else None}
                       for d in store().drafts.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    for c in store().consents.everywhere(person):
        if c.revoked_at is None:
            c.revoked_at = now()
            store().consents.save(c)
    found = store().drafts.everywhere(person)
    for d in found:
        d.instruction, d.output, d.person_id = "", "", None
        store().drafts.save(d)
    return len(found)
