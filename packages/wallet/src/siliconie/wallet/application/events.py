"""What wallet tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("wallet.moved")
class Moved:
    wallet: UUID
    person: UUID
    kind: str  # top_up, payment, refund, sent, received, withdrawal or returned
    amount: str  # a decimal, such as "-2000.00"; above zero, money in
    balance: str
    currency: str
    place: UUID | None  # where it was spent, or the place that gave it back
    other_person: UUID | None = None  # who it was sent to, or came from
    note: str = ""


@event("wallet.top_up.settled")
class TopUpSettled:
    top_up: UUID
    wallet: UUID
    person: UUID
    amount: str
    credited: str  # what reached the wallet
    currency: str
    status: str  # done, failed, or kept (paid, but not in the wallet)


@event("wallet.withdrawal.settled")
class WithdrawalSettled:
    withdrawal: UUID
    wallet: UUID
    person: UUID
    amount: str
    received: str  # what the phone got
    currency: str
    status: str  # done, or failed (the money is back in the wallet)


EVENTS = [Moved, TopUpSettled, WithdrawalSettled]
