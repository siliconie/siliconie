"""Trades. A trade is one deal for a quantity of goods between a seller (a place) and a buyer (a person), followed
stage by stage, each step said plainly:

    agreed      the seller wrote down the price and terms agreed
    ordered     the buyer ordered it (with their purchase order number, if any)
    confirmed   the seller confirmed: the deposit and the rest are billed
    preparing   the seller is getting the goods and papers ready
    inspected   sampling, weighing or inspection recorded
    dispatched  handed to the carrier: the goods leave the lot they came from
    delivered   the buyer says they arrived, with what was short or wrong
    settled     delivered AND every invoice paid in full
    closed      done

A trade can be cancelled until it's dispatched. It's never settled because a price was agreed or a payment was
started: only billing saying both invoices are paid, after delivery, settles it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

AGREED, ORDERED, CONFIRMED, PREPARING, INSPECTED, DISPATCHED, DELIVERED, SETTLED, CLOSED, CANCELLED = (
    "agreed", "ordered", "confirmed", "preparing", "inspected", "dispatched", "delivered", "settled", "closed",
    "cancelled")
NEXT = {AGREED: (ORDERED,), ORDERED: (CONFIRMED,), CONFIRMED: (PREPARING, INSPECTED, DISPATCHED),
        PREPARING: (INSPECTED, DISPATCHED), INSPECTED: (DISPATCHED,), DISPATCHED: (DELIVERED,),
        DELIVERED: (SETTLED, CLOSED), SETTLED: (CLOSED,), CLOSED: (), CANCELLED: ()}
CANCELLABLE = (AGREED, ORDERED, CONFIRMED, PREPARING, INSPECTED)
INCOTERMS = ("EXW", "FCA", "FOB", "CFR", "CIF", "DAP", "DPU", "DDP")
SOURCE = "trades.trade"


@dataclass
class Trade:
    id: UUID
    container_id: UUID
    reference: str
    person_id: UUID
    title: str
    quantity: Decimal
    unit: str
    unit_price: Decimal
    currency: str
    total: Decimal
    lot_id: UUID | None = None
    quote_id: UUID | None = None  # carried on from an accepted quote, whose invoices it uses
    deposit_percent: int = 0
    deposit: Decimal = Decimal("0")
    incoterm: str = "EXW"
    delivery_place: str = ""
    delivery_by: date | None = None
    terms: str = ""
    stage: str = AGREED
    po_number: str = ""
    inspection: dict = field(default_factory=dict)
    shipment: dict = field(default_factory=dict)
    received: dict = field(default_factory=dict)
    timeline: list[dict] = field(default_factory=list)  # [{"stage", "at", "by", "note"}]
    disputed: bool = False
    dispute_note: str = ""
    deposit_invoice: UUID | None = None
    deposit_token: str = ""
    balance_invoice: UUID | None = None
    balance_token: str = ""
    made_by: UUID | None = None
    note: str = ""
    created_at: datetime | None = None
