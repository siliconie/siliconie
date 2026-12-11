"""How PayLink's records are shown: in full to a place's administrators, and only what a payer needs on the
public page."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from ..domain import rules
from ..domain.entities import Link, LinkPayment


def _money(value: Any) -> str | None:
    return None if value is None else str(value)


def address(link: Link, base: str) -> str:
    return f"{base.rstrip('/')}/{link.slug}" if base else ""


def link(item: Link, now: datetime, base: str = "") -> dict[str, Any]:
    return {"id": item.id, "slug": item.slug, "url": address(item, base), "title": item.title,
            "description": item.description, "currency": item.currency, "amount_type": item.amount_type,
            "amount": _money(item.amount), "min_amount": _money(item.min_amount),
            "max_amount": _money(item.max_amount), "active": item.active, "max_uses": item.max_uses,
            "expires_at": item.expires_at, "use_count": item.use_count, "collected": _money(item.collected),
            "payable": not rules.payable(item, now), "not_payable_because": rules.payable(item, now) or None,
            "created_by": item.created_by, "created_at": item.created_at, "updated_at": item.updated_at}


def public(item: Link, now: datetime) -> dict[str, Any]:
    why = rules.payable(item, now)
    return {"slug": item.slug, "title": item.title, "description": item.description, "currency": item.currency,
            "amount_type": item.amount_type, "amount": _money(item.amount), "min_amount": _money(item.min_amount),
            "max_amount": _money(item.max_amount), "payable": not why, "not_payable_because": why or None}


def payment(p: LinkPayment) -> dict[str, Any]:
    return {"id": p.id, "link": p.link_id, "amount": str(p.amount), "currency": p.currency, "status": p.status,
            "payment": p.payment_id, "payer_name": p.payer_name, "detail": p.detail, "created_at": p.created_at,
            "settled_at": p.settled_at}


def for_payer(p: LinkPayment) -> dict[str, Any]:
    return {"id": p.id, "amount": str(p.amount), "currency": p.currency, "status": p.status, "detail": p.detail}
