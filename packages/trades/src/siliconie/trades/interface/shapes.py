"""How trades are shown."""
from __future__ import annotations

from typing import Any

from ..domain import entities as e


def trade(x: e.Trade) -> dict[str, Any]:
    return {"id": x.id, "place": x.container_id, "reference": x.reference, "person": x.person_id, "title": x.title,
            "quantity": x.quantity, "unit": x.unit, "unit_price": x.unit_price, "currency": x.currency,
            "total": x.total, "lot": x.lot_id, "quote": x.quote_id, "deposit_percent": x.deposit_percent, "deposit": x.deposit,
            "incoterm": x.incoterm, "delivery_place": x.delivery_place, "delivery_by": x.delivery_by,
            "terms": x.terms, "stage": x.stage, "po_number": x.po_number, "inspection": x.inspection,
            "shipment": x.shipment, "received": x.received, "timeline": x.timeline, "disputed": x.disputed,
            "dispute_note": x.dispute_note, "deposit_invoice": x.deposit_invoice, "deposit_token": x.deposit_token,
            "balance_invoice": x.balance_invoice, "balance_token": x.balance_token, "note": x.note,
            "created_at": x.created_at}
