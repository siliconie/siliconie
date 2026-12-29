"""What tender keeps: tenders with their addenda, questions and invitations; bids; and awards."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

# Tenders
DRAFT, OPEN, CLOSED, OPENED, EVALUATED, AWARDING, AWARDED, CANCELLED = (
    "draft", "open", "closed", "opened", "evaluated", "awarding", "awarded", "cancelled")
STATUSES = (DRAFT, OPEN, CLOSED, OPENED, EVALUATED, AWARDING, AWARDED, CANCELLED)

PUBLIC, INVITED = "public", "invited"
WORKS, GOODS, SERVICES, CONSULTING = "works", "goods", "services", "consulting"
CATEGORIES = (WORKS, GOODS, SERVICES, CONSULTING)
# How the buyer procures. It is told to bidders and changes no rule here; `visibility` says who may bid.
METHODS = ("open_national", "open_international", "restricted", "quotation", "single_source", "force_account",
           "framework")

# Bids
SUBMITTED, MISSED, WITHDRAWN, DISQUALIFIED, WON, LOST, DECLINED = (
    "submitted", "missed", "withdrawn", "disqualified", "won", "lost", "declined")

# Awards
PROPOSED, GIVEN, REFUSED, TAKEN_BACK, ACCEPTED = "proposed", "given", "refused", "taken_back", "accepted"

MAX_DOCUMENTS, MAX_NEEDS, MAX_INVITED = 50, 30, 200
MAX_BIDS = 2000  # as many as scoring can rank
MOST_TOTAL = Decimal("1e15")  # one absurd bid must not stop the others from being evaluated


@dataclass
class Tender:
    id: UUID
    container_id: UUID  # the buyer
    title: str
    reference: str = ""
    description: str = ""
    category: str = WORKS
    visibility: str = PUBLIC
    method: str = ""  # one of METHODS, or not said
    bill_id: UUID | None = None
    version_id: UUID | None = None  # the frozen bill bids are priced on
    closes_at: datetime | None = None
    questions_until: datetime | None = None  # None: until it closes
    needs: list[UUID] = field(default_factory=list)  # kinds of credentials, the platform's
    criteria: list[dict[str, Any]] = field(default_factory=list)  # what people score, as scoring takes it
    price_weight: Decimal = Decimal("100")
    pass_mark: Decimal | None = None  # the least percentage of what people score
    scorers_needed: int = 1
    validity_days: int = 90  # how long bids stand after the deadline
    security: str = ""  # the bid security asked for, if any: its form, who may issue it
    security_amount: Decimal | None = None  # the least it must be, in the bill's currency
    site_visit_at: datetime | None = None
    site_visit: str = ""  # where to meet, whom to ask
    notes: str = ""  # the staff's own; never shown outside
    show_result: bool = False  # let everyone see who won, and for how much
    documents: list[UUID] = field(default_factory=list)
    status: str = DRAFT
    sheet_id: UUID | None = None
    reason: str = ""  # why it was cancelled
    created_by: UUID | None = None
    created_at: datetime | None = None
    published_at: datetime | None = None
    opened_at: datetime | None = None
    opened_by: UUID | None = None
    evaluated_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class Addendum:
    id: UUID
    tender_id: UUID
    number: int
    text: str
    documents: list[UUID] = field(default_factory=list)
    closes_at: datetime | None = None  # the new deadline, when it moved
    new_bill: bool = False
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Question:
    id: UUID
    tender_id: UUID
    person_id: UUID | None  # never shown to the buyer or to other bidders
    text: str
    place_id: UUID | None = None
    answer: str = ""
    answered_by: UUID | None = None
    created_at: datetime | None = None
    answered_at: datetime | None = None


@dataclass
class Invitation:
    id: UUID
    tender_id: UUID
    place_id: UUID | None = None
    person_id: UUID | None = None


@dataclass
class Bid:
    id: UUID
    tender_id: UUID
    person_id: UUID | None  # who bids, or who acts for the place
    place_id: UUID | None = None  # None: the person bids as themself
    status: str = DRAFT
    offer_id: UUID | None = None  # the rates it was submitted with
    improved_id: UUID | None = None  # better rates agreed after the evaluation
    improve: str = ""  # what the buyer asked to improve, while that is open
    note: str = ""
    security: str = ""  # the bid security given: who issued it, its number
    security_amount: Decimal | None = None
    documents: list[UUID] = field(default_factory=list)
    changed: bool = False  # the bill changed after it was submitted, so it must be submitted again
    reason: str = ""  # why it was disqualified or declined
    entry_id: UUID | None = None  # in scoring
    passed: bool | None = None
    rank: int | None = None
    score: Decimal | None = None
    created_at: datetime | None = None
    submitted_at: datetime | None = None


@dataclass
class Award:
    id: UUID
    tender_id: UUID
    container_id: UUID
    bid_id: UUID
    offer_id: UUID
    amount: Decimal
    currency: str
    note: str = ""
    status: str = PROPOSED
    proposed_by: UUID | None = None
    created_at: datetime | None = None
    finished_at: datetime | None = None
