"""What an event is: something happening at a time and place, with kinds of ticket, and the people registered for
it. Each seat registered gets a pass (the passes package) to show at the door."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

DRAFT, PUBLISHED, CANCELLED = "draft", "published", "cancelled"
STATUSES = (DRAFT, PUBLISHED, CANCELLED)
PLACE, EVERYONE = "place", "everyone"  # members of the place see it, or anyone signed in who has the link
VISIBILITIES = (PLACE, EVERYONE)
PENDING, CONFIRMED, WITHDRAWN = "pending", "confirmed", "cancelled"  # a registration
REG_STATUSES = (PENDING, CONFIRMED, WITHDRAWN)
HOLD_MINUTES = 30  # how long seats wait for a payment to be confirmed
MOST_TYPES, MOST_PER_ORDER = 20, 50
SUBJECT = "events.registration"  # what its passes are for


@dataclass
class Event:
    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    kind: str = ""  # an open label: conference, concert, workshop, service, match
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    venue: str = ""
    online_url: str = ""  # only people with a confirmed seat see it
    capacity: int | None = None  # seats across all tickets; none is unlimited
    visibility: str = PLACE
    status: str = DRAFT
    reason: str = ""  # why it was called off
    created_by: UUID | None = None
    created_at: datetime | None = None
    published_at: datetime | None = None


@dataclass
class TicketType:
    id: UUID
    event_id: UUID
    name: str
    price: Decimal = Decimal("0")
    currency: str = "TZS"
    quantity: int | None = None  # seats of this kind; none is limited only by the event
    per_order: int = 10
    sales_start: datetime | None = None
    sales_end: datetime | None = None
    description: str = ""
    position: int = 0
    on_sale: bool = True


@dataclass
class Registration:
    id: UUID
    container_id: UUID
    event_id: UUID
    ticket_type_id: UUID
    person_id: UUID | None
    name: str = ""  # who it is for, when staff registered someone without an account
    seats: int = 1
    amount: Decimal = Decimal("0")
    currency: str = "TZS"
    status: str = PENDING
    payment_id: UUID | None = None
    checked_in: int = 0  # seats let in at the door
    created_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
    note: str = ""
