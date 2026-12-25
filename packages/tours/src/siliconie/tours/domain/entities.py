"""Tours. A tour (a safari, a climb, a city walk) has an itinerary day by day, a price for adults and for children,
a deposit percent and a cancellation policy. It runs on departures: dates with so many seats. A traveller books
seats on a departure: at once where the tour takes instant bookings, else on request for staff to accept. A
booking that's accepted is billed through billing: the deposit now, the balance so many days before setting off.
It's confirmed once the deposit is paid, and given up if the deposit isn't paid in time."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

CATEGORIES = ("safari", "beach", "culture", "trek", "city", "adventure", "other")
DIFFICULTIES = ("easy", "moderate", "hard")
INSTANT, REQUEST = "instant", "request"
DRAFT, PUBLISHED, ARCHIVED = "draft", "published", "archived"
SCHEDULED, CANCELLED, DONE = "scheduled", "cancelled", "done"
REQUESTED, HELD, CONFIRMED, PAID, DECLINED, COMPLETED = "requested", "held", "confirmed", "paid", "declined", "completed"
TAKES_SEATS = (REQUESTED, HELD, CONFIRMED, PAID)
SOURCE = "tours.booking"
MOST_DAYS = 60


@dataclass
class Tour:
    id: UUID
    container_id: UUID
    title: str
    slug: str
    currency: str = "USD"
    adult_price: Decimal = Decimal("0")
    child_price: Decimal | None = None  # none: as an adult
    summary: str = ""
    description: str = ""
    category: str = "safari"
    region: str = ""
    destinations: list[str] = field(default_factory=list)
    duration_days: int = 1
    difficulty: str = "easy"
    min_age: int | None = None
    group_max: int = 12
    booking_mode: str = REQUEST
    inclusions: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    itinerary: list[dict] = field(default_factory=list)  # [{"day", "title", "description"}]
    deposit_percent: int = 30
    balance_due_days: int = 30
    hold_hours: int = 48
    cancellation: list[dict] = field(default_factory=list)  # [{"days_before", "refund_percent"}], most days first
    status: str = DRAFT
    created_at: datetime | None = None


@dataclass
class Departure:
    id: UUID
    tour_id: UUID
    container_id: UUID
    starts_on: date
    ends_on: date
    seats: int
    price: Decimal | None = None  # none: the tour's
    status: str = SCHEDULED
    guide_id: UUID | None = None
    vehicle: str = ""
    notes: str = ""
    created_at: datetime | None = None


@dataclass
class Booking:
    id: UUID
    container_id: UUID
    reference: str
    tour_id: UUID
    departure_id: UUID
    person_id: UUID
    adults: int
    children: int = 0
    currency: str = "USD"
    total: Decimal = Decimal("0")
    deposit: Decimal = Decimal("0")
    status: str = REQUESTED
    contact_name: str = ""
    contact_phone: str = ""
    contact_email: str = ""
    travellers: list[dict] = field(default_factory=list)  # [{"name", "age", "nationality"}]
    requests: str = ""
    policy: list[dict] = field(default_factory=list)  # the cancellation policy when booked
    deposit_invoice: UUID | None = None
    deposit_token: str = ""
    balance_invoice: UUID | None = None
    balance_token: str = ""
    hold_until: datetime | None = None
    decision_note: str = ""
    cancel_reason: str = ""
    refunded: Decimal = Decimal("0")
    created_at: datetime | None = None
    confirmed_at: datetime | None = None
    cancelled_at: datetime | None = None
