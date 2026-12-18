"""What commerce keeps: people's carts, orders (one per place per checkout) with their lines, refunds, returns and
reviews. Prices on an order are what they were when it was placed."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ZERO = Decimal("0.00")

# Orders: placed -> paid -> fulfilled; placed or paid -> cancelled.
PLACED, PAID, FULFILLED, CANCELLED = "placed", "paid", "fulfilled", "cancelled"
ORDER_STATUSES = (PLACED, PAID, FULFILLED, CANCELLED)

# How an order reaches the buyer: nothing to carry (digital goods, services), picked up, or delivered.
NONE, PICKUP, DELIVERY = "none", "pickup", "delivery"
METHODS = (NONE, PICKUP, DELIVERY)

# How a line is fulfilled, from its offer's kind: handed over at once (digital goods, subscriptions), done (services),
# or carried (goods).
DIGITAL, SERVICE, PHYSICAL, SUBSCRIPTION = "digital", "service", "physical", "subscription"
HANDED_OVER = (DIGITAL, SUBSCRIPTION)
VARIANT = "inventory.variant"  # the offer type carts took before there were others

# Lines: pending -> in_progress / ready -> completed; any open step -> failed or cancelled; failed -> pending.
PENDING, IN_PROGRESS, READY, COMPLETED, FAILED = "pending", "in_progress", "ready", "completed", "failed"
LINE_STATUSES = (PENDING, IN_PROGRESS, READY, COMPLETED, FAILED, CANCELLED)
OPEN_LINES = (PENDING, IN_PROGRESS, READY, FAILED)

# Returns: requested -> approved -> received -> refunded; requested -> rejected.
REQUESTED, APPROVED, REJECTED, RECEIVED, REFUNDED = "requested", "approved", "rejected", "received", "refunded"

ORDER = "commerce.order"  # billing's source type for an order's invoice
REFUND_SENT, REFUND_DONE, REFUND_FAILED = "sent", "done", "failed"  # a refund sent online, given, or refused


@dataclass
class CartLine:
    id: UUID
    person: UUID
    offer_id: UUID
    container_id: UUID
    quantity: Decimal
    added_at: datetime | None = None
    offer_type: str = VARIANT
    slot: datetime | None = None  # the start of the slot chosen, for a service booked by the slot


@dataclass
class Order:
    id: UUID
    number: str
    container_id: UUID
    buyer: UUID
    buyer_name: str = ""
    status: str = PLACED
    currency: str = ""
    subtotal: Decimal = ZERO
    shipping_fee: Decimal = ZERO
    discount: Decimal = ZERO  # taken off by promotions, beyond lower prices on the lines
    discount_note: str = ""  # what for, such as "3 for 10,000; Code SAVE10"
    total: Decimal = ZERO
    refunded: Decimal = ZERO
    refund_due: Decimal = ZERO
    method: str = NONE
    address: dict[str, Any] = field(default_factory=dict)
    phone: str = ""
    note: str = ""
    eta_days: int | None = None
    pickup_code: str = ""  # the buyer shows it when collecting, or gives it to the driver
    invoice_id: UUID | None = None
    invoice_token: str = ""
    shipment_id: str = ""
    tracking_code: str = ""
    checkout: str = ""  # the checkout key: placing it again answers the same orders
    cancel_reason: str = ""
    placed_at: datetime | None = None
    expires_at: datetime | None = None
    paid_at: datetime | None = None
    fulfilled_at: datetime | None = None
    cancelled_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class OrderLine:
    id: UUID
    order_id: UUID
    container_id: UUID
    offer_id: UUID
    item_id: UUID
    title: str
    kind: str
    fulfilment: str
    quantity: Decimal
    unit_price: Decimal
    total: Decimal
    options: dict[str, str] = field(default_factory=dict)
    status: str = PENDING
    detail: dict[str, Any] = field(default_factory=dict)  # scheduled_at, grants, failure reason...
    returned: Decimal = Decimal("0")
    position: int = 0
    completed_at: datetime | None = None
    offer_type: str = VARIANT


@dataclass
class Refund:
    """Money given back to the buyer: recorded by the place once it gave it (``done``), or sent online through the
    payments that paid the order (``sent`` until the provider answers, then ``done`` or ``failed``)."""

    id: UUID
    order_id: UUID
    container_id: UUID
    amount: Decimal
    method: str = ""
    reference: str = ""
    return_id: UUID | None = None
    by: UUID | None = None
    at: datetime | None = None
    status: str = "done"
    payment_id: UUID | None = None  # the payments package's refund, for one sent online
    detail: str = ""  # why one sent online failed


@dataclass
class Return:
    id: UUID
    order_id: UUID
    line_id: UUID
    container_id: UUID
    person: UUID
    quantity: Decimal
    reason: str
    status: str = REQUESTED
    note: str = ""  # the place's answer
    amount: Decimal = ZERO  # to refund, set when approved
    created_at: datetime | None = None
    decided_at: datetime | None = None
    received_at: datetime | None = None
    refunded_at: datetime | None = None


@dataclass
class Review:
    id: UUID
    line_id: UUID
    order_id: UUID
    item_id: UUID
    container_id: UUID
    person: UUID
    rating: int
    comment: str = ""
    reply: str = ""
    replied_at: datetime | None = None
    created_at: datetime | None = None
