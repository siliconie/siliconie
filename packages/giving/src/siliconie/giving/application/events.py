"""What giving tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("giving.gift.recorded")
class GiftRecorded:
    gift: UUID
    container: UUID
    person: UUID | None
    fund: UUID
    fund_name: str
    amount: str
    currency: str
    receipt: str


@event("giving.gift.voided")
class GiftVoided:
    gift: UUID
    container: UUID
    receipt: str
    reason: str


@event("giving.pledge.fulfilled")
class PledgeFulfilled:
    pledge: UUID
    container: UUID
    person: UUID
    fund_name: str
    total: str


@event("giving.statement.issued")
class StatementIssued:
    statement: UUID
    container: UUID
    person: UUID
    year: int
    total: str
    currency: str


EVENTS = [GiftRecorded, GiftVoided, PledgeFulfilled, StatementIssued]
