"""What rentals tells other packages."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from siliconie.kernel import event


@event("rentals.lease.started")
class LeaseStarted:
    lease: UUID
    container: UUID
    unit: UUID
    tenant: UUID | None
    unit_name: str
    starts_on: date


@event("rentals.lease.ended")
class LeaseEnded:
    lease: UUID
    container: UUID
    unit: UUID
    tenant: UUID | None
    unit_name: str
    ended_on: date
    deposit_returned: str
    deposit_kept: str


@event("rentals.charge.paid")
class ChargePaid:
    charge: UUID
    lease: UUID
    container: UUID
    kind: str
    period: str
    amount: str


EVENTS = [LeaseStarted, LeaseEnded, ChargePaid]
