"""What tender tells other packages. Nothing says who bid, or for how much, before a tender is awarded."""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from siliconie.kernel import event


@event("tender.tender.published")
class TenderPublished:
    tender: UUID
    container: UUID
    visibility: str


@event("tender.invitation.sent")
class InvitationSent:
    """Somebody may bid now: when the tender is published, or at once when it is open already."""

    tender: UUID
    container: UUID
    invitation: UUID


@event("tender.tender.amended")
class TenderAmended:
    tender: UUID
    container: UUID
    number: int
    new_bill: bool


@event("tender.tender.closing")
class TenderClosing:
    """A day is left."""

    tender: UUID
    container: UUID


@event("tender.tender.closed")
class TenderClosed:
    tender: UUID
    container: UUID


@event("tender.tender.cancelled")
class TenderCancelled:
    tender: UUID
    container: UUID


@event("tender.question.asked")
class QuestionAsked:
    tender: UUID
    container: UUID
    question: UUID


@event("tender.question.answered")
class QuestionAnswered:
    tender: UUID
    container: UUID
    question: UUID


@event("tender.bid.improve_asked")
class ImproveAsked:
    tender: UUID
    container: UUID
    bid: UUID


@event("tender.bid.improved")
class BidImproved:
    tender: UUID
    container: UUID
    bid: UUID


@event("tender.award.given")
class AwardGiven:
    """Approved: the winner is to accept or decline."""

    award: UUID
    tender: UUID
    container: UUID


@event("tender.award.accepted")
class AwardAccepted:
    """Agreed by both sides: enough to make a contract from."""

    award: UUID
    tender: UUID
    container: UUID
    place: UUID | None  # the winner: a place, or
    person: UUID | None  # the person who bid, or who acted for the place
    bill: UUID
    version: UUID
    offer: UUID
    amount: Decimal
    currency: str


@event("tender.award.declined")
class AwardDeclined:
    award: UUID
    tender: UUID
    container: UUID


@event("tender.award.lapsed")
class AwardLapsed:
    """The buyer took it back, because the winner did not answer, say."""

    award: UUID
    tender: UUID
    container: UUID


EVENTS = [TenderPublished, InvitationSent, TenderAmended, TenderClosing, TenderClosed, TenderCancelled, QuestionAsked,
          QuestionAnswered, ImproveAsked, BidImproved, AwardGiven, AwardAccepted, AwardDeclined, AwardLapsed]
