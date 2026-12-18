"""Inventory's records.

An INVENTORY is one stock list of a place ("Main store", "Warehouse"). Every place has a main one whose id comes from
the place's id, so it never needs looking up and cannot be removed. Each inventory has its own CATEGORY tree.

An ITEM is anything the place offers. Its ``kind`` is an open word; three have their own parts:
    physical   weight and size, for delivery later
    digital    DELIVERABLES handed to each buyer: a file, an access link, or a licence key from a pool
    service    how long it takes, how many at a time, and where it happens
Any other kind (such as ``ticket``) behaves like a physical item without the delivery details.

Every item has at least one VARIANT, its default. When an item declares OPTIONS (``size: S, M, L``), each variant
names one value of each, and has its own SKU, barcode, price and stock. A BUNDLE is an item made of other variants,
each with a quantity; selling it moves their stock.

A PRICE is a base price, a discount percent, a tax rate and a transport amount; its total is worked out, never typed.
Every change of a variant's price or cost is kept. The cost (what the place pays) never leaves the place.

STOCK is optional for each item. A tracked variant has an on-hand quantity and an append-only ledger of MOVEMENTS;
on hand is their sum. Quantities are decimals, so kilos and litres work. A RESERVATION holds stock while a buyer pays;
it is released when it expires or is called off, and becomes a sale when committed. An item may keep BATCHES, each
with a lot number and an expiry date; what leaves goes first-expiring-first-out.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

PHYSICAL, DIGITAL, SERVICE = "physical", "digital", "service"
DRAFT, ACTIVE, ARCHIVED = "draft", "active", "archived"
ITEM_STATUSES = (DRAFT, ACTIVE, ARCHIVED)

# Stock movements. Manual ones are what a stock keeper records by hand.
OPENING, RECEIPT, SALE, SALE_VOID, RETURN, ADJUSTMENT, COUNT, WASTE, TRANSFER_OUT, TRANSFER_IN = (
    "opening", "receipt", "sale", "sale_void", "return", "adjustment", "count", "waste", "transfer_out", "transfer_in")
MOVEMENTS = (OPENING, RECEIPT, SALE, SALE_VOID, RETURN, ADJUSTMENT, COUNT, WASTE, TRANSFER_OUT, TRANSFER_IN)
MANUAL = (RECEIPT, RETURN, ADJUSTMENT, WASTE)
ADDING = (OPENING, RECEIPT, SALE_VOID, RETURN, TRANSFER_IN)  # always add
TAKING = (SALE, WASTE, TRANSFER_OUT)  # always take

HELD, COMMITTED, RELEASED = "held", "committed", "released"
BOOKED = "booked"  # a service slot paid for

FILE, LINK, KEYS = "file", "link", "keys"
DELIVERABLE_KINDS = (FILE, LINK, KEYS)

TEXT, NUMBER, DATE, FLAG, CHOICE = "text", "number", "date", "flag", "choice"
FIELD_KINDS = (TEXT, NUMBER, DATE, FLAG, CHOICE)

OK, LOW, OUT = "ok", "low", "out"

ZERO = Decimal("0")
MONEY_ZERO = Decimal("0.00")


@dataclass
class Inventory:
    id: UUID
    container_id: UUID
    name: str
    main: bool = False
    position: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Category:
    id: UUID
    container_id: UUID
    inventory_id: UUID
    name: str
    parent_id: UUID | None = None
    position: int = 0
    created_at: datetime | None = None


@dataclass
class Field:
    """An extra field a place names for its items, such as "Dosage form"."""

    id: UUID
    container_id: UUID
    key: str
    label: str
    kind: str = TEXT
    choices: list[str] = field(default_factory=list)
    required: bool = False
    position: int = 0


@dataclass
class Item:
    id: UUID
    container_id: UUID
    inventory_id: UUID
    title: str
    kind: str
    currency: str
    created_by: UUID
    status: str = DRAFT
    description: str = ""
    category_id: UUID | None = None
    pictures: list[str] = field(default_factory=list)  # stored file ids, the first is the cover
    media: list[dict[str, Any]] = field(default_factory=list)  # pictures and videos with captions and matches
    tags: list[str] = field(default_factory=list)
    brand: str = ""
    unit: str = ""  # what one is: "bottle", "kg", "hour"
    attributes: dict[str, Any] = field(default_factory=dict)  # the place's extra fields, by key
    options: list[dict[str, Any]] = field(default_factory=list)  # [{"name": "size", "values": ["S", "M"]}]
    tracked: bool = False  # stock is counted
    batches: bool = False  # stock is kept in batches with expiry dates
    components: list[dict[str, Any]] = field(default_factory=list)  # a bundle: [{"variant", "quantity"}]
    details: dict[str, Any] = field(default_factory=dict)  # the kind's own parts: weight, duration...
    created_at: datetime | None = None
    updated_at: datetime | None = None
    published_at: datetime | None = None

    @property
    def bundle(self) -> bool:
        return bool(self.components)


@dataclass
class Variant:
    id: UUID
    item_id: UUID
    container_id: UUID
    options: dict[str, str] = field(default_factory=dict)
    sku: str = ""
    barcode: str = ""
    base_price: Decimal = MONEY_ZERO
    discount_percent: Decimal = ZERO
    tax_rate: Decimal = ZERO
    transport: Decimal = MONEY_ZERO
    price: Decimal = MONEY_ZERO  # the total, worked out
    cost: Decimal | None = None
    default: bool = False
    active: bool = True
    position: int = 0
    on_hand: Decimal = ZERO
    reserved: Decimal = ZERO
    reorder_level: Decimal | None = None
    alerted: str = OK  # the last level announced, so low and out are told once per crossing
    picture: str = ""  # a stored file id: how this variant looks (the item's pictures show otherwise)

    @property
    def available(self) -> Decimal:
        return self.on_hand - self.reserved


@dataclass
class PriceChange:
    id: UUID
    variant_id: UUID
    container_id: UUID
    base_price: Decimal
    discount_percent: Decimal
    tax_rate: Decimal
    transport: Decimal
    price: Decimal
    cost: Decimal | None
    by: UUID | None
    at: datetime
    note: str = ""


@dataclass
class Movement:
    id: UUID
    variant_id: UUID
    container_id: UUID
    kind: str
    delta: Decimal
    balance_after: Decimal
    batch_id: UUID | None = None
    reference: str = ""
    note: str = ""
    by: UUID | None = None
    at: datetime | None = None


@dataclass
class Batch:
    id: UUID
    variant_id: UUID
    container_id: UUID
    lot: str
    expiry_date: date | None = None
    on_hand: Decimal = ZERO
    created_at: datetime | None = None


@dataclass
class Booking:
    """A service's slot held while the buyer pays (``held`` until ``expires_at``), then ``booked``; ``released``
    when it was let go or cancelled."""

    id: UUID
    container_id: UUID
    item_id: UUID
    variant_id: UUID
    starts_at: datetime
    ends_at: datetime
    quantity: Decimal
    reference: str  # what holds it, such as an order
    person: UUID | None = None
    status: str = HELD
    expires_at: datetime | None = None
    created_at: datetime | None = None


@dataclass
class Reservation:
    id: UUID
    container_id: UUID
    reference: str  # what holds it, such as an order
    variant_id: UUID
    quantity: Decimal
    expires_at: datetime
    status: str = HELD
    created_at: datetime | None = None


@dataclass
class Deliverable:
    """What a buyer of a digital item gets: a stored file, an access link, or one licence key from a pool."""

    id: UUID
    item_id: UUID
    container_id: UUID
    kind: str
    label: str = ""
    variant_id: UUID | None = None  # only for one variant; empty: every variant
    file_id: UUID | None = None
    url: str = ""
    downloads: int | None = None  # how many times each buyer may download the file; empty: no limit
    days: int | None = None  # how long each buyer may use it; empty: for good
    position: int = 0


@dataclass
class Key:
    id: UUID
    deliverable_id: UUID
    container_id: UUID
    value: str
    grant_id: UUID | None = None  # set once handed out
    created_at: datetime | None = None


@dataclass
class Grant:
    """One deliverable handed to one person for one sale (``reference``)."""

    id: UUID
    deliverable_id: UUID
    item_id: UUID
    container_id: UUID
    person: UUID
    reference: str
    key_id: UUID | None = None
    downloads: int = 0
    expires_at: datetime | None = None
    revoked: bool = False
    created_at: datetime | None = None
