"""What pos keeps.

A **sale** is what a till rang up: lines of inventory's variants, priced by inventory, never by the till, and paid one
way. Cash and credit are done at once. Mobile money **waits** while the buyer confirms on their phone, with the stock
held; it is **done** once payments says the money came, or **failed**. A sale is never changed after that, only
**voided**: the stock comes back and the money is put right in the books."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0.00")

CASH, MOBILE_MONEY, CREDIT, CARD = "cash", "mobile_money", "credit", "card"
METHODS = (CASH, MOBILE_MONEY, CREDIT, CARD)
PAID_LATER = (MOBILE_MONEY, CARD)  # waiting while the buyer pays on their phone, or on the card page

WAITING, DONE, FAILED, VOIDED = "waiting", "done", "failed", "voided"
STATUSES = (WAITING, DONE, FAILED, VOIDED)

MAX_LINES = 200
MOST = Decimal("9999999999999.99")
OFFLINE_DAYS = 30  # how long a till may hold a sale it rang up without a connection
HOLD_MINUTES = 15  # how long stock is held while the buyer confirms on their phone


@dataclass
class Sale:
    id: UUID
    container_id: UUID
    number: int  # the receipt number, counted per place
    reference: str  # the till's own, so that sending it again answers the first
    method: str
    status: str
    lines: list[dict[str, Any]]  # variant, item, title, options, sku, quantity, unit_price, total
    total: Decimal
    currency: str
    tendered: Decimal | None = None  # cash handed over
    change: Decimal | None = None
    customer_id: UUID | None = None  # credit's customer, for a sale on credit
    payment_id: UUID | None = None  # the mobile money payment
    refund_id: UUID | None = None  # the payment that gave it back
    entry_id: UUID | None = None  # the entry pos posted for a cash sale
    note: str = ""
    failure: str = ""
    void_reason: str = ""
    sold_at: datetime | None = None  # when the till rang it up, which may be before it was sent
    created_by: UUID | None = None  # the cashier
    created_at: datetime | None = None
    voided_by: UUID | None = None
    voided_at: datetime | None = None
    updated_at: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)
