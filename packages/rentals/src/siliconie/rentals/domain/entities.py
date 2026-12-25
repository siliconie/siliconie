"""Rentals: a place lets out properties (a block of flats, a house, shops, a hostel), each with units. A unit is let
to a tenant on a lease; each month the lease bills its rent through billing, and a deposit is billed when it starts.
Ending a lease frees the unit and gives back the deposit, less what the place keeps for damage or rent owed."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

PROPERTY_KINDS = ("apartments", "house", "commercial", "hostel", "land", "other")
ACTIVE, ARCHIVED = "active", "archived"
VACANT, OCCUPIED, MAINTENANCE = "vacant", "occupied", "maintenance"
UNIT_STATUSES = (VACANT, OCCUPIED, MAINTENANCE)
ENDED = "ended"
RENT, DEPOSIT, UTILITY, OTHER = "rent", "deposit", "utility", "other"
EXTRA_KINDS = (UTILITY, OTHER)
BILLED, PAID, VOID = "billed", "paid", "void"
SOURCE = "rentals.charge"  # what billing's invoices for charges say they are for


@dataclass
class Property:
    id: UUID
    container_id: UUID
    name: str
    kind: str = "apartments"
    address: str = ""
    note: str = ""
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Unit:
    id: UUID
    container_id: UUID
    property_id: UUID
    name: str
    rent: Decimal = Decimal("0")
    deposit: Decimal = Decimal("0")
    bedrooms: int = 0
    note: str = ""
    status: str = VACANT
    created_at: datetime | None = None


@dataclass
class Lease:
    id: UUID
    container_id: UUID
    unit_id: UUID
    starts_on: date
    rent: Decimal
    currency: str = "TZS"
    ends_on: date | None = None  # none: it runs on until ended
    deposit: Decimal = Decimal("0")
    due_day: int = 1  # the day of the month rent is due, 1 to 28
    tenant_id: UUID | None = None  # the tenant, when they have an account
    tenant_name: str = ""
    tenant_phone: str = ""
    tenant_email: str = ""
    status: str = ACTIVE
    ended_on: date | None = None
    deposit_kept: Decimal = Decimal("0")
    deposit_returned: Decimal = Decimal("0")
    end_note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Charge:
    id: UUID
    container_id: UUID
    lease_id: UUID
    kind: str
    amount: Decimal
    due_on: date
    period: str = ""  # the month, such as 2026-12, for rent
    description: str = ""
    invoice_id: UUID | None = None
    invoice_token: str = ""
    status: str = BILLED
    created_at: datetime | None = None
