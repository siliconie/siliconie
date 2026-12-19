"""A person's data in affiliates: the programs they joined and what they earned, and the codes they came
through as a buyer."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context

from ..domain import entities as e
from .ports import store


def export(ctx: Context, person: UUID) -> dict[str, Any]:
    s = store()
    mine = s.affiliates.of_person(person)
    return {
        "affiliate_of": [{"place": str(a.container_id), "code": a.code, "status": a.status,
                          "payout_note": a.payout_note, "clicks": a.clicks,
                          "joined_at": a.joined_at.isoformat() if a.joined_at else None,
                          "commissions": [{"order": c.order_number, "amount": str(c.amount),
                                           "currency": c.currency, "status": c.status}
                                          for c in s.commissions.of_affiliate(a.id)]} for a in mine],
        "bought_through": [{"order": c.order_number, "place": str(c.container_id)}
                           for c in s.commissions.of_buyer(person)],
    }


def erase(ctx: Context, person: UUID) -> int:
    """Their codes stop and lose their name and payout details; what places paid stays in the books, unnamed.
    Codes they came through as a buyer are forgotten."""
    s = store()
    mine, bought = s.affiliates.of_person(person), s.commissions.of_buyer(person)
    for a in mine:
        a.person = None
        a.payout_note = ""
        a.status = e.LEFT
        s.affiliates.save(a)
    s.referrals.forget_buyer(person)
    for c in bought:
        c.buyer = None
        s.commissions.save(c)
    return len(mine) + len(bought)
