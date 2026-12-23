"""Payments' events: a payment succeeded or failed. They carry ids and amounts, never a person's number."""
from uuid import UUID

from siliconie.kernel import event


@event("payments.payment.succeeded")
class PaymentSucceeded:
    payment: UUID
    container: UUID
    kind: str  # charge, payout or refund
    amount: str  # a decimal, such as "2000.00"
    currency: str
    method: str
    provider: str
    purpose: str
    reference: str
    refund_of: UUID | None = None
    test: bool = False  # a test payment: no money moved


@event("payments.payment.failed")
class PaymentFailed:
    payment: UUID
    container: UUID
    kind: str
    amount: str
    currency: str
    purpose: str
    reference: str
    refund_of: UUID | None = None
    test: bool = False


ALL = [PaymentSucceeded, PaymentFailed]
