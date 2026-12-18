"""What promotions keeps: a place's promotions, and each use of one (held by an order until it is called off)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

ZERO = Decimal("0.00")

# How a promotion applies: by itself to whatever it covers (a sale), or when the buyer gives its code.
SALE, CODE = "sale", "code"
KINDS = (SALE, CODE)

# What it gives: a percentage or an amount off, a price for a number of units together, or free delivery.
PERCENT, AMOUNT, BUNDLE, FREE_DELIVERY = "percent", "amount", "bundle", "free_delivery"
BENEFITS = (PERCENT, AMOUNT, BUNDLE, FREE_DELIVERY)

# What it covers: everything the place sells, some items, or what is in some categories (and those under them).
ALL, ITEMS, CATEGORIES = "all", "items", "categories"
SCOPES = (ALL, ITEMS, CATEGORIES)

HELD, RELEASED = "held", "released"  # a use: counted, or given back when its order was called off


@dataclass
class Promotion:
    id: UUID
    container_id: UUID
    kind: str
    benefit: str
    created_by: UUID
    name: str = ""
    code: str = ""  # upper case, for a code; one place has each code once
    value: Decimal = ZERO  # the percentage, or the amount, taken off
    bundle_quantity: int = 0  # for a bundle: this many units together...
    bundle_price: Decimal = ZERO  # ...cost this
    scope: str = ALL
    targets: list[str] = field(default_factory=list)  # item or category ids, by scope
    currency: str = ""  # for amounts and bundle prices; empty for a percentage that works in any
    min_subtotal: Decimal = ZERO  # what what it covers must come to, before it applies
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    max_uses: int | None = None  # in all
    max_per_person: int | None = None
    uses: int = 0  # held uses
    active: bool = True  # False once ended by hand
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Redemption:
    id: UUID
    promotion_id: UUID
    container_id: UUID
    reference: str  # what used it, such as "commerce.order:<id>"
    amount: Decimal = ZERO  # what it took off
    person: UUID | None = None
    status: str = HELD
    at: datetime | None = None
    released_at: datetime | None = None
