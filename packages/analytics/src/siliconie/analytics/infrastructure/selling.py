"""Purchases from commerce, where it is installed: each paid line counts as a purchase of its thing."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from siliconie.kernel import Context, on

from siliconie.commerce.interface import api as commerce

from ..application import collecting
from ..domain import entities as e
from .subjects import listing_or

_SOURCE = {"inventory.variant": "inventory.item"}


def _money(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value)) if value is not None else None
    except InvalidOperation:
        return None


def _lines(order: Any) -> list[dict[str, Any]]:
    found = commerce.order(order)
    return (found or {}).get("lines") or []


@on("commerce.order.paid")
def paid(ctx: Context, event: Any) -> None:
    for line in _lines(event.order):
        source = _SOURCE.get(line.get("offer_type"), line.get("offer_type") or "")
        subject = line.get("item") or line.get("offer")
        if not source or not subject:
            continue
        subject_type, subject_id = listing_or(source, subject)
        collecting.record(e.PURCHASE, subject_type, subject_id, person=event.buyer, container=event.container,
                          value=_money(line.get("total")), props={"quantity": str(line.get("quantity") or "")})


LISTENERS = [paid]
