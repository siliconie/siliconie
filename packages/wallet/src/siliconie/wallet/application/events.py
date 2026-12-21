"""What wallet tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("wallet.moved")
class Moved:
    wallet: UUID
    person: UUID
    kind: str  # top_up, payment or refund
    amount: str  # a decimal, such as "-2000.00"; above zero, money in
    balance: str
    currency: str
    place: UUID | None  # where it was spent, or the place that gave it back


@event("wallet.top_up.settled")
class TopUpSettled:
    top_up: UUID
    wallet: UUID
    person: UUID
    amount: str
    credited: str  # what reached the wallet
    currency: str
    status: str  # done, failed, or kept (paid, but not in the wallet)


EVENTS = [Moved, TopUpSettled]
