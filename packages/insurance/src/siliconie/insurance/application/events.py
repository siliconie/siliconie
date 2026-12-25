"""What insurance tells other packages."""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from siliconie.kernel import event


@event("insurance.claim.decided")
class Decided:
    claim: UUID
    container: UUID
    status: str  # approved, partly_approved or rejected
    approved: Decimal


@event("insurance.claim.paid")
class Paid:
    claim: UUID
    container: UUID
    amount: Decimal


EVENTS = [Decided, Paid]
