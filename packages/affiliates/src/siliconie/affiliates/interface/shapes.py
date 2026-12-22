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
            "on_fees": p.on_fees, "earn_days": p.earn_days, "to_wallet": p.to_wallet, "updated_at": p.updated_at}


def affiliate(a: e.Affiliate, name: str = "", *, staff: bool = True) -> dict[str, Any]:
    out = {"id": a.id, "place": a.container_id, "code": a.code, "status": a.status,
           "percent": str(a.percent) if a.percent is not None else None, "payout_note": a.payout_note,
           "clicks": a.clicks, "joined_at": a.joined_at, "decided_at": a.decided_at}
    if staff:
        out["person"] = a.person
        out["name"] = name or None
    return out


def commission(c: e.Commission, *, staff: bool = True, places: dict[UUID, str] | None = None) -> dict[str, Any]:
    out = {"id": c.id, "affiliate": c.affiliate_id, "order": c.order_id, "order_number": c.order_number,
           "source": c.source, "business": c.business,
           "business_name": (places or {}).get(c.business) if c.business else None,
           "currency": c.currency, "base": str(c.base), "percent": str(c.percent), "amount": str(c.amount),
           "status": c.status, "adjustment": c.adjustment, "note": c.note or None, "matures_at": c.matures_at,
           "payout": c.payout_id, "created_at": c.created_at}
    if not staff:
        out.pop("order")  # the affiliate sees the order's number, never the order
    return out


def place_names(ids: Iterable[UUID | None]) -> dict[UUID, str]:
    from siliconie.container.interface import api as containers

    return containers.names([i for i in set(ids) if i])


def commissions(rows: list[e.Commission], *, staff: bool = True) -> list[dict[str, Any]]:
    places = place_names(c.business for c in rows)
    return [commission(c, staff=staff, places=places) for c in rows]


def referred_places(rows: list[e.Referral]) -> list[dict[str, Any]]:
    places = place_names(r.buyer for r in rows)
    return [{"id": r.id, "place": r.buyer, "place_name": places.get(r.buyer), "affiliate": r.affiliate_id,
             "at": r.at, "earns_until": r.expires_at} for r in rows]


def payout(p: e.Payout) -> dict[str, Any]:
    return {"id": p.id, "affiliate": p.affiliate_id, "currency": p.currency, "amount": str(p.amount),
            "method": p.method, "reference": p.reference, "note": p.note, "commissions": len(p.commissions),
            "created_at": p.created_at}
