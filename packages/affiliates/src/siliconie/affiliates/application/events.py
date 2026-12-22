"""What affiliates tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("affiliates.affiliate.joined")
class AffiliateJoined:
    affiliate: UUID
    container: UUID
    person: UUID
    status: str


@event("affiliates.commission.earned")
class CommissionEarned:
    """A referred buyer paid: the affiliate earns ``amount`` once it waits out returns."""

    commission: UUID
    affiliate: UUID
    container: UUID
    order: UUID
    amount: str
    currency: str


@event("affiliates.payout.recorded")
class PayoutRecorded:
    payout: UUID
    affiliate: UUID
    container: UUID
    amount: str
    currency: str


@event("affiliates.place.referred")
class PlaceReferred:
    """A place directly under the platform was referred to its fee program by ``affiliate``."""

    affiliate: UUID
    container: UUID
    place: UUID


EVENTS = [AffiliateJoined, CommissionEarned, PayoutRecorded, PlaceReferred]
