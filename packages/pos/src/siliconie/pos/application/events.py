"""What pos tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("pos.sale.done")
class SaleDone:
    sale: UUID
    container: UUID
    number: int
    method: str
    total: str  # a decimal, such as "12500.00"
    currency: str
    cashier: UUID | None


@event("pos.sale.failed")
class SaleFailed:
    sale: UUID
    container: UUID
    number: int
    cashier: UUID | None


@event("pos.sale.voided")
class SaleVoided:
    sale: UUID
    container: UUID
    number: int
    method: str
    total: str
    currency: str
    reason: str
    by: UUID | None


EVENTS = [SaleDone, SaleFailed, SaleVoided]
