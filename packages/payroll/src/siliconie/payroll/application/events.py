"""What payroll tells other packages. Never amounts: they are private."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("payroll.run.approved")
class Approved:
    run: UUID
    container: UUID
    by: UUID | None


@event("payroll.run.paid")
class Paid:
    run: UUID
    container: UUID
    by: UUID | None


EVENTS = [Approved, Paid]
