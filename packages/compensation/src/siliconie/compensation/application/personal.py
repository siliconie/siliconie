"""A person's data in compensation: what they are and were paid, proposals about them, and their benefits."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    benefits = s.benefits.everywhere(person)
    named = {p.id: p.name for p in s.plans.many({b.plan_id for b in benefits})}
    return {"pay": [{"place": str(x.container_id), "kind": x.kind, "name": x.name, "amount": str(x.amount),
                     "currency": x.currency, "frequency": x.frequency, "start_on": str(x.start_on),
                     "end_on": str(x.end_on or "")} for x in s.lines.everywhere(person)],
            "benefits": [{"place": str(b.container_id), "plan": named.get(b.plan_id, ""), "status": b.status,
                          "dependants": b.dependants} for b in benefits]}


def erase(ctx: Context, person: UUID) -> int:
    """Their dependants' names go. What they were paid stays with the place: it must keep pay records."""
    s = store()
    found = [b for b in s.benefits.everywhere(person) if b.dependants]
    for b in found:
        b.dependants = []
        s.benefits.save(b)
    return len(found)
