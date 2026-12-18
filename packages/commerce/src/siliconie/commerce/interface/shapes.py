"""How commerce's records are shown. Money and quantities are decimal strings."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain import entities as e


def money(value: Decimal | None) -> str | None:
    return None if value is None else str(Decimal(value).quantize(Decimal("0.01")))


def qty(value: Decimal) -> str:
    return format(Decimal(value).normalize(), "f")


def line(x: e.OrderLine) -> dict[str, Any]:
    return {"id": x.id, "offer_type": x.offer_type, "offer": x.offer_id,
            "variant": x.offer_id if x.offer_type == e.VARIANT else None, "item": x.item_id, "title": x.title,
            "options": x.options, "kind": x.kind, "fulfilment": x.fulfilment, "quantity": qty(x.quantity),
            "unit_price": money(x.unit_price), "total": money(x.total), "status": x.status, "detail": x.detail,
            "list_price": (x.detail or {}).get("list_price"), "promotion": (x.detail or {}).get("promotion") or None,
            "returned": qty(x.returned), "completed_at": x.completed_at}


def brief(o: e.Order) -> dict[str, Any]:
    return {"id": o.id, "number": o.number, "place": o.container_id, "status": o.status, "currency": o.currency,
            "total": money(o.total), "method": o.method, "placed_at": o.placed_at, "paid_at": o.paid_at}


def order(o: e.Order, lines: list[e.OrderLine], *, buyer: bool, refunds: list[e.Refund] | None = None,
          returns: list[e.Return] | None = None) -> dict[str, Any]:
    out = {**brief(o), "buyer": o.buyer, "buyer_name": o.buyer_name, "subtotal": money(o.subtotal),
           "shipping_fee": money(o.shipping_fee), "discount": money(o.discount),
           "discount_note": o.discount_note or None, "refunded": money(o.refunded), "refund_due": money(o.refund_due),
           "address": o.address, "phone": o.phone, "note": o.note, "eta_days": o.eta_days,
           "invoice": o.invoice_id, "invoice_token": o.invoice_token or None, "tracking_code": o.tracking_code or None,
           "expires_at": o.expires_at, "fulfilled_at": o.fulfilled_at, "cancelled_at": o.cancelled_at,
           "cancel_reason": o.cancel_reason or None, "lines": [line(x) for x in lines],
           "refunds": [refund(r) for r in refunds or []], "returns": [ret(r) for r in returns or []]}
    if buyer:  # only the buyer holds the code they show at pickup or give the driver
        out["pickup_code"] = o.pickup_code or None
    return out


def refund(r: e.Refund) -> dict[str, Any]:
    return {"id": r.id, "amount": money(r.amount), "method": r.method, "reference": r.reference,
            "return": r.return_id, "at": r.at, "status": r.status, "online": r.payment_id is not None,
            "detail": r.detail}


def ret(r: e.Return) -> dict[str, Any]:
    return {"id": r.id, "order": r.order_id, "line": r.line_id, "quantity": qty(r.quantity), "reason": r.reason,
            "status": r.status, "note": r.note, "amount": money(r.amount), "created_at": r.created_at,
            "decided_at": r.decided_at, "received_at": r.received_at, "refunded_at": r.refunded_at}


def review(r: e.Review, name: str = "") -> dict[str, Any]:
    return {"id": r.id, "item": r.item_id, "rating": r.rating, "comment": r.comment, "by": name,
            "reply": r.reply or None, "replied_at": r.replied_at, "created_at": r.created_at}


def cart(groups: list[dict[str, Any]]) -> dict[str, Any]:
    out = []
    for g in groups:
        out.append({**g, "subtotal": money(g["subtotal"]), "discount": money(g.get("discount")),
                    "total": money(g.get("total", g["subtotal"])),
                    "lines": [{**x, "quantity": qty(x["quantity"]), "unit_price": money(x["unit_price"]),
                               "list_price": money(x.get("list_price")), "total": money(x["total"])}
                              for x in g["lines"]]})
    return {"places": out}
