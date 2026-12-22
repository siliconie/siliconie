"""A person's data in leave: their balances and requests, everywhere."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    return {"balances": [{"place": str(b.container_id), "kind": str(b.kind_id), "year": b.year,
                          "allowance": str(b.allowance), "carried": str(b.carried),
                          "adjustment": str(b.adjustment), "note": b.note} for b in s.balances.everywhere(person)],
            "requests": [{"place": str(r.container_id), "kind": str(r.kind_id), "start_on": str(r.start_on),
                          "end_on": str(r.end_on), "days": str(r.days), "reason": r.reason, "status": r.status}
                         for r in s.requests.everywhere(person)]}


def erase(ctx: Context, person: UUID) -> int:
    """Reasons and notes go; the days taken stay, as employers must keep them."""
    s = store()
    found = s.requests.everywhere(person)
    for r in found:
        r.reason = ""
        s.requests.save(r)
    for b in s.balances.everywhere(person):
        b.note = ""
        s.balances.save(b)
    return len(found)
