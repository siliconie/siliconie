"""How affiliates' records are shown. Money is decimal strings."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from ..domain import entities as e


def names(people: Iterable[UUID | None]) -> dict[UUID, str]:
    from siliconie.identity.interface import api as identity

    found = identity.actors([p for p in set(people) if p])
    return {k: v.display_name for k, v in found.items()}


def program(p: e.Program | None) -> dict[str, Any] | None:
    if p is None:
        return None
    return {"id": p.id, "place": p.container_id, "percent": str(p.percent), "window_days": p.window_days,
            "hold_days": p.hold_days, "open": p.open, "terms": p.terms, "active": p.active,
            "updated_at": p.updated_at}


def affiliate(a: e.Affiliate, name: str = "", *, staff: bool = True) -> dict[str, Any]:
    out = {"id": a.id, "place": a.container_id, "code": a.code, "status": a.status,
           "percent": str(a.percent) if a.percent is not None else None, "payout_note": a.payout_note,
           "clicks": a.clicks, "joined_at": a.joined_at, "decided_at": a.decided_at}
    if staff:
        out["person"] = a.person
        out["name"] = name or None
    return out


def commission(c: e.Commission, *, staff: bool = True) -> dict[str, Any]:
    out = {"id": c.id, "affiliate": c.affiliate_id, "order": c.order_id, "order_number": c.order_number,
           "currency": c.currency, "base": str(c.base), "percent": str(c.percent), "amount": str(c.amount),
           "status": c.status, "adjustment": c.adjustment, "note": c.note or None, "matures_at": c.matures_at,
           "payout": c.payout_id, "created_at": c.created_at}
    if not staff:
        out.pop("order")  # the affiliate sees the order's number, never the order
    return out


def payout(p: e.Payout) -> dict[str, Any]:
    return {"id": p.id, "affiliate": p.affiliate_id, "currency": p.currency, "amount": str(p.amount),
            "method": p.method, "reference": p.reference, "note": p.note, "commissions": len(p.commissions),
            "created_at": p.created_at}
