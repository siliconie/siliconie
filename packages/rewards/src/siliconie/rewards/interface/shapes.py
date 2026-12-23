"""How rewards' records look to callers."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def points(p: e.Points) -> dict[str, Any]:
    return {"id": str(p.id), "code": p.code, "name": p.name, "transferable": p.transferable, "most": p.most,
            "active": p.active}


def entry(x: e.Entry) -> dict[str, Any]:
    return {"id": str(x.id), "points": str(x.points_id), "person": str(x.person_id), "kind": x.kind,
            "amount": x.amount, "balance": x.balance, "reason": x.reason, "at": x.at,
            "other": str(x.other_id) if x.other_id else None,
            "redemption": str(x.redemption_id) if x.redemption_id else None}


def offer(o: e.Offer) -> dict[str, Any]:
    return {"id": str(o.id), "points": str(o.points_id), "name": o.name, "price": o.price,
            "description": o.description, "stock": o.stock, "per_person": o.per_person, "starts_at": o.starts_at,
            "ends_at": o.ends_at, "active": o.active}


def redemption(r: e.Redemption) -> dict[str, Any]:
    return {"id": str(r.id), "reward": str(r.offer_id), "points": str(r.points_id), "person": str(r.person_id),
            "price": r.price, "status": r.status, "created_at": r.created_at, "given_at": r.given_at}
