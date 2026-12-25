"""Bookings: a place offers services (a haircut, a consultation, a room for a night, a seat on a tour) that its
resources (a stylist, a doctor, a room, a car) deliver in their opening hours. People book an open slot; a deposit
is paid through payments where the service asks for one, and staff approve the booking where it needs it. A
reminder goes out the day before; afterwards staff mark it done or a no-show."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

ACTIVE, ARCHIVED = "active", "archived"
MEMBERS, ANYONE = "members", "anyone"
HELD, REQUESTED, CONFIRMED = "held", "requested", "confirmed"  # waiting for payment, for staff, or booked
CANCELLED, DECLINED, DONE, NO_SHOW = "cancelled", "declined", "done", "no_show"
TAKEN = (HELD, REQUESTED, CONFIRMED)  # what fills a slot
HOLD_MINUTES = 30
MOST_DAYS = 31  # a search for slots covers at most this many days
PERSON, ROOM, THING = "person", "room", "thing"
RESOURCE_KINDS = (PERSON, ROOM, THING)


@dataclass
class Service:
    id: UUID
    container_id: UUID
    name: str
    summary: str = ""
    minutes: int = 60
    buffer_minutes: int = 0  # kept free after each booking
    capacity: int = 1  # people in one slot (more for a class or a tour)
    price: Decimal = Decimal("0")
    deposit: Decimal = Decimal("0")  # paid when booking; 0: nothing paid up front
    currency: str = "TZS"
    needs_approval: bool = False
    open_to: str = MEMBERS  # members of the place, or anyone signed in
    lead_minutes: int = 60  # the least notice a booking needs
    horizon_days: int = 60  # how far ahead people can book
    cancel_hours: int = 24  # cancelling at least this long before gets the deposit back
    resources: list[str] = field(default_factory=list)
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Resource:
    id: UUID
    container_id: UUID
    name: str
    kind: str = PERSON
    person_id: UUID | None = None  # the staff member, for a person
    time_zone: str = "Africa/Dar_es_Salaam"
    hours: list[dict[str, Any]] = field(default_factory=list)  # [{"day": 0-6 (Monday 0), "start": "09:00", "end": "17:00"}]
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Block:
    """Time a resource is away: leave, repairs, a holiday."""

    id: UUID
    container_id: UUID
    resource_id: UUID
    starts_at: datetime
    ends_at: datetime
    reason: str = ""


@dataclass
class Booking:
    id: UUID
    container_id: UUID
    service_id: UUID
    resource_id: UUID
    starts_at: datetime
    ends_at: datetime
    person_id: UUID | None = None  # who booked, when signed in
    name: str = ""  # for a booking staff made for someone
    phone: str = ""
    seats: int = 1
    status: str = HELD
    amount: Decimal = Decimal("0")  # the deposit
    currency: str = "TZS"
    payment_id: UUID | None = None
    paid: bool = False
    note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
