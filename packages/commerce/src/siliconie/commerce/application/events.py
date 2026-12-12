"""Commerce's events. Each is emitted in the order's place once the change is saved. Money is in decimal strings."""
from uuid import UUID

from siliconie.kernel import event


@event("commerce.order.placed")
class OrderPlaced:
    order: UUID
    container: UUID
    buyer: UUID
    number: str
    total: str
    currency: str


@event("commerce.order.paid")
class OrderPaid:
    """Paid: the place prepares it; digital goods were handed over."""

    order: UUID
    container: UUID
    buyer: UUID
    number: str
    total: str
    currency: str


@event("commerce.order.fulfilled")
class OrderFulfilled:
    order: UUID
    container: UUID
    buyer: UUID
    number: str


@event("commerce.order.cancelled")
class OrderCancelled:
    order: UUID
    container: UUID
    buyer: UUID
    number: str
    reason: str
    refund_due: str


@event("commerce.line.changed")
class LineChanged:
    """A line moved on: ready to collect, scheduled, on its way, done or failed."""

    line: UUID
    order: UUID
    container: UUID
    buyer: UUID
    title: str
    status: str
    previous: str


@event("commerce.return.requested")
class ReturnRequested:
    return_id: UUID
    order: UUID
    container: UUID
    buyer: UUID
    number: str


@event("commerce.return.decided")
class ReturnDecided:
    return_id: UUID
    order: UUID
    container: UUID
    buyer: UUID
    number: str
    status: str
    note: str


@event("commerce.refund.recorded")
class RefundRecorded:
    refund: UUID
    order: UUID
    container: UUID
    buyer: UUID
    number: str
    amount: str
    currency: str


@event("commerce.review.posted")
class ReviewPosted:
    review: UUID
    item: UUID
    container: UUID
    rating: int


ALL = [OrderPlaced, OrderPaid, OrderFulfilled, OrderCancelled, LineChanged, ReturnRequested, ReturnDecided,
       RefundRecorded, ReviewPosted]
