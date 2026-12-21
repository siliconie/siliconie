"""What credit tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("credit.movement.made")
class MovementMade:
    movement: UUID
    container: UUID
    customer: UUID
    kind: str  # charge, payment, adjustment, refund or undo
    delta: str  # a decimal, such as "-2000.00"; above zero, they owe more
    balance: str  # what they owe after it
    currency: str
    source: str
    reference: str
    by: UUID | None


@event("credit.limit.near")
class LimitNear:
    customer: UUID
    container: UUID
    balance: str
    limit: str
    currency: str
    reached: bool  # all of it is used, not only 90 percent
    by: UUID | None


@event("credit.repayment.settled")
class RepaymentSettled:
    repayment: UUID
    container: UUID
    customer: UUID
    amount: str
    currency: str
    status: str  # paid or failed
    asked_by: UUID | None


EVENTS = [MovementMade, LimitNear, RepaymentSettled]
