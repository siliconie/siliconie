"""What settlement tells other packages, once the change is saved."""
from uuid import UUID

from siliconie.kernel import event


@event("settlement.payout.paid")
class PayoutPaid:
    payout: UUID
    payer: UUID
    payee: UUID
    currency: str
    amount: str


EVENTS = [PayoutPaid]
