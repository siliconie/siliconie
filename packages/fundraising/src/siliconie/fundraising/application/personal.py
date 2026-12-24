"""A person's data in fundraising: what they gave. Erasing them takes their name and message off the wall; the gifts
stay with the place as its record of money received."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"gifts": [{"place": str(g.container_id), "campaign": str(g.campaign_id), "amount": str(g.amount),
                       "currency": g.currency, "status": g.status, "public": g.public, "message": g.message,
                       "created_at": str(g.created_at or "")} for g in store().gifts.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    found = store().gifts.everywhere(person)
    for g in found:
        g.name, g.message, g.public = "", "", False
        store().gifts.save(g)
    return len(found)
