"""Points, their history, rewards and redemptions."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

AWARDED, TAKEN, SPENT, SENT, RECEIVED, REFUNDED = "awarded", "taken", "spent", "sent", "received", "refunded"
KINDS = (AWARDED, TAKEN, SPENT, SENT, RECEIVED, REFUNDED)
ISSUED, GIVEN, CANCELLED = "issued", "given", "cancelled"
MOST_AT_ONCE = 1_000_000


@dataclass
class Points:
    """A place's kind of points."""

    id: UUID
    container_id: UUID
    code: str
    name: str
    transferable: bool = False
    most: int | None = None  # the most anyone may hold
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Entry:
    """One change to someone's points."""

    id: UUID
    container_id: UUID
    points_id: UUID
    person_id: UUID
    kind: str
    amount: int  # what it added (above nothing) or took (below)
    balance: int  # what they held after it
    reason: str = ""
    key: str = ""  # makes an award happen once
    by: UUID | None = None
    other_id: UUID | None = None  # who sent or received
    redemption_id: UUID | None = None
    at: datetime | None = None


@dataclass
class Offer:
    """A reward that costs points."""

    id: UUID
    container_id: UUID
    points_id: UUID
    name: str
    price: int
    description: str = ""
    stock: int | None = None  # how many are left; None: no limit
    per_person: int | None = None  # the most one person may ever take
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    active: bool = True
    created_at: datetime | None = None

    def open(self, now: datetime) -> bool:
        return (self.active and (self.stock is None or self.stock > 0)
                and (self.starts_at is None or self.starts_at <= now) and (self.ends_at is None or now < self.ends_at))


@dataclass
class Redemption:
    id: UUID
    container_id: UUID
    offer_id: UUID
    points_id: UUID
    person_id: UUID
    price: int
    status: str = ISSUED
    created_at: datetime | None = None
    given_at: datetime | None = None
    given_by: UUID | None = None
