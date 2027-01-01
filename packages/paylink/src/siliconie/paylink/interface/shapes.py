"""How PayLink's records are shown: in full to a place's administrators, and only what a payer needs on the
public page."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from ..domain import rules
from ..domain import pfm
from ..domain.entities import Link, LinkPayment
from ..domain.pfm import Contribution, Request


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
            "sign_in": item.sign_in, "form": item.form_id, "created_by": item.created_by,
            "created_at": item.created_at, "updated_at": item.updated_at}


def public(item: Link, now: datetime, methods: list[str] | None = None,
           card_fields: list[str] | None = None) -> dict[str, Any]:
    why = rules.payable(item, now)
    return {"slug": item.slug, "title": item.title, "description": item.description, "currency": item.currency,
            "amount_type": item.amount_type, "amount": _money(item.amount), "min_amount": _money(item.min_amount),
            "max_amount": _money(item.max_amount), "payable": not why, "not_payable_because": why or None,
            "sign_in": item.sign_in,
            # how it can be paid now, such as ["mobile_money", "card"]
            "methods": methods if methods is not None else ["mobile_money"],
            # for a card, what the payer must give beyond an email and a name, such as ["phone", "address", "city"]
            "card_fields": card_fields or [],
            # the payer answers this form, in this place, before paying (form.fill.show and form.fill.submit)
            "form": {"id": item.form_id, "container": item.container_id} if item.form_id else None}


def payment(p: LinkPayment) -> dict[str, Any]:
    return {"id": p.id, "link": p.link_id, "amount": str(p.amount), "currency": p.currency, "status": p.status,
            "payment": p.payment_id, "payer_name": p.payer_name, "payer": p.payer_id, "details": p.response_id,
            "detail": p.detail, "created_at": p.created_at,
            "settled_at": p.settled_at}


def for_payer(p: LinkPayment, next_url: str = "") -> dict[str, Any]:
    return {"id": p.id, "amount": str(p.amount), "currency": p.currency, "status": p.status, "detail": p.detail,
            "next_url": next_url}


# -- Pay For Me -----------------------------------------------------------------

def _request_base(r: Request, reserved: Decimal) -> dict[str, Any]:
    return {"slug": r.slug, "title": r.title, "currency": r.currency, "target": str(r.target),
            "collected": str(r.collected), "remaining": str(pfm.remaining(r, reserved)), "state": r.state,
            "reason": r.reason, "contributors": r.contributors, "message": r.message, "expires_at": r.expires_at,
            "share": r.parent_id is not None, "depth": r.depth}


def request(r: Request, reserved: Decimal, contributions: list[Contribution], base: str = "",
            parent_slug: str = "") -> dict[str, Any]:
    """In full: for the requester and the place."""
    return {**_request_base(r, reserved), "id": r.id, "place": r.container_id, "link": r.link_id, "answer": r.answer_id,
            "purpose": r.purpose, "reference": r.reference,
            "requester": r.requester, "show_contributors": r.show_contributors, "limits": r.limits,
            "parent": parent_slug or None, "url": f"{base.rstrip('/')}/{r.slug}" if base else "",
            "funded_at": r.funded_at, "closed_at": r.closed_at, "created_at": r.created_at,
            "contributions": [contribution(c) for c in contributions]}


def request_summary(r: Request, base: str = "") -> dict[str, Any]:
    return {"id": r.id, "slug": r.slug, "title": r.title, "currency": r.currency, "target": str(r.target),
            "collected": str(r.collected), "state": r.state, "share": r.parent_id is not None,
            "expires_at": r.expires_at, "created_at": r.created_at,
            "url": f"{base.rstrip('/')}/{r.slug}" if base else ""}


def contribution(c: Contribution) -> dict[str, Any]:
    return {"id": c.id, "amount": str(c.amount), "currency": c.currency, "status": c.status, "name": c.name,
            "message": c.message, "anonymous": c.anonymous, "late": c.late, "share": c.share_id,
            "person": c.person, "payment": c.payment_id, "detail": c.detail, "created_at": c.created_at,
            "settled_at": c.settled_at}


def public_request(r: Request, reserved: Decimal, contributions: list[Contribution], at: datetime,
                   parent_slug: str = "", shares: list[Request] | None = None, yours: bool = False
                   ) -> dict[str, Any]:
    """For the public page: who chipped in (their names unless hidden), never their numbers; the shares still
    collecting towards it (they count once fully paid); and ``yours`` when the viewer asked for it."""
    shown = [{"name": pfm.public_name(c, r.show_contributors), "amount": str(c.amount),
              "message": c.message if r.show_contributors and not c.anonymous else "",
              "share": c.share_id is not None, "at": c.settled_at}
             for c in contributions if c.status in pfm.COUNTED and not c.late]
    why = pfm.why_closed(r, at)
    collecting = [{"slug": s.slug, "title": s.title, "target": str(s.target), "collected": str(s.collected),
                   "expires_at": s.expires_at} for s in shares or [] if s.state == pfm.OPEN]
    return {**_request_base(r, reserved), "open": not why, "closed_because": why or None,
            "parent": parent_slug or None, "contributions": shown, "collecting": collecting, "yours": yours}


def for_contributor(c: Contribution, next_url: str = "") -> dict[str, Any]:
    return {"id": c.id, "amount": str(c.amount), "currency": c.currency, "status": c.status,
            "detail": c.detail if c.status == pfm.FAILED else "", "next_url": next_url}
