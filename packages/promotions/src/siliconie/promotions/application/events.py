"""What promotions tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("promotions.promotion.used")
class PromotionUsed:
    """A promotion took something off: ``reference`` says what used it, such as an order."""

    promotion: UUID
    container: UUID
    reference: str
    amount: str
    person: UUID | None = None


EVENTS = [PromotionUsed]
