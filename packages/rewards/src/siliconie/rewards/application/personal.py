"""A person's data in rewards: their points and their history."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    return {"balances": [{"place": str(c), "points": str(p), "balance": b}
                         for c, p, b in store().balances.everywhere(person)],
            "history": [{"place": str(x.container_id), "kind": x.kind, "amount": x.amount, "reason": x.reason,
                         "at": x.at.isoformat() if x.at else None} for x in store().entries.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Balances and history stay with the place; only the free-text reasons are cleared."""
    return store().entries.clear_reasons(person)
