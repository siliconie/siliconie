"""PayLink's records: a link a place shares, and each payment made through it.

A link asks for money: a fixed amount, or one the payer chooses (between an optional least and most). With no
limit on uses and no end it works like a donation page; with ``max_uses`` 1 like a one-time invoice. Whether it is
expired or used up is never stored: ``rules.payable`` works it out. Each payment is a real payment of the
payments package, with the purpose ``paylink.payment``; the link keeps a count and a total of those that succeeded.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

FIXED, OPEN = "fixed", "open"
AMOUNT_TYPES = (FIXED, OPEN)
PENDING, SENT, SUCCEEDED, FAILED = "pending", "sent", "succeeded", "failed"


@dataclass
class Link:
    id: UUID
    container_id: UUID
    slug: str  # what the shared address carries; not the id
    title: str
    currency: str
    amount_type: str = FIXED
    amount: Decimal | None = None  # for a fixed link
    min_amount: Decimal | None = None  # for an open link: the least and most a payer may give
    max_amount: Decimal | None = None
    description: str = ""  # plain text, shown as text, never as HTML
    active: bool = True
    max_uses: int | None = None
    expires_at: datetime | None = None
    use_count: int = 0
    collected: Decimal = Decimal("0")
    sign_in: bool = False  # payers must be signed in
    form_id: UUID | None = None  # a form, in the link's place, payers answer before paying
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class LinkPayment:
    id: UUID
    container_id: UUID
    link_id: UUID
    amount: Decimal
    currency: str
    status: str = PENDING
    payment_id: UUID | None = None
    payer_name: str = ""
    payer_id: UUID | None = None  # the signed-in person who paid
    response_id: UUID | None = None  # their answer to the link's form
    detail: str = ""
    created_at: datetime | None = None
    settled_at: datetime | None = None
