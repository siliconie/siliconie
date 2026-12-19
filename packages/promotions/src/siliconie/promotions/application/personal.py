"""A person's data in promotions: the promotions they used."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"used": [{"promotion": str(r.promotion_id), "place": str(r.container_id), "reference": r.reference,
                      "amount": str(r.amount), "status": r.status, "at": r.at.isoformat() if r.at else None}
                     for r in store().redemptions.of_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    s = store()
    used = s.redemptions.of_person(person)
    for r in used:
        r.person = None
        s.redemptions.save(r)
    return len(used)
