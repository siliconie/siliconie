"""What remittances tell other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("remittances.remittance.submitted")
class Submitted:
    remittance: UUID
    container: UUID
    recipient: UUID
    month: str
    total_due: str
    paid_amount: str


@event("remittances.remittance.confirmed")
class Confirmed:
    remittance: UUID
    container: UUID
    recipient: UUID
    month: str
    received_amount: str
    preparer: UUID | None


@event("remittances.remittance.disputed")
class Disputed:
    remittance: UUID
    container: UUID
    recipient: UUID
    month: str
    reason: str
    preparer: UUID | None


EVENTS = [Submitted, Confirmed, Disputed]
