"""A person's data in claims: the claims they filed for themself. Erasing keeps each claim (the place's record of
what it decided and paid) without what they wrote."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"claims": [{"subject_type": c.subject_type, "subject_id": c.subject_id, "kind": c.kind,
                        "amount": str(c.amount), "currency": c.currency, "description": c.description,
                        "status": c.status, "decision": c.decision} for c in store().claims.all_by_person(person)]}


def erase(ctx: Context, person: UUID) -> int:
    count = 0
    for c in store().claims.all_by_person(person):
        c.description, c.claimant_person = "", None
        store().claims.save(c)
        count += 1
    return count
