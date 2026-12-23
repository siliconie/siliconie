"""A person's data in events: what they registered for. Erasing them clears the name on registrations made for
them; the registrations stay with the place, as its record of who came and what was paid."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"registrations": [{"place": str(r.container_id), "event": str(r.event_id), "seats": r.seats,
                               "amount": str(r.amount), "currency": r.currency, "status": r.status,
                               "created_at": str(r.created_at or "")} for r in store().registrations.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    found = store().registrations.everywhere(person)
    for r in found:
        r.name = ""
        store().registrations.save(r)
    return len(found)
