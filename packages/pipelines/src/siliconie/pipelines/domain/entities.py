"""What pipelines keeps.

A **pipeline** is a place's board: sales deals, leads, job applicants, a purchase process. It has **stages** in
order; each is ``open``, or a last one where cards are ``won`` or ``lost``. A stage has default odds (a deal in
"Proposal" closes half the time, say) and may mark cards **stale** that sit in it too long.

A **card** moves through one pipeline: a title, an amount in the pipeline's currency, odds of its own or its
stage's, an expected day to close, the member who looks after it, and what it is about (a contact, a candidate),
a record another package plugs in as a ``pipelines.subject``. Each move is kept. A card **promoted** to another
pipeline is won here and goes on there, as a lead becomes a deal."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

CARD = "card"  # the type other packages name a card by
OPEN, WON, LOST = "open", "won", "lost"
KINDS = (OPEN, WON, LOST)

TEMPLATES = {  # name -> stages: (name, kind, odds)
    "sales": [("Lead in", OPEN, 10), ("Qualified", OPEN, 25), ("Proposal", OPEN, 50), ("Negotiation", OPEN, 75),
              ("Won", WON, 100), ("Lost", LOST, 0)],
    "leads": [("New", OPEN, 5), ("Contacted", OPEN, 15), ("Qualified", OPEN, 40), ("Converted", WON, 100),
              ("Unqualified", LOST, 0)],
    "hiring": [("Applied", OPEN, 5), ("Screening", OPEN, 15), ("Interview", OPEN, 40), ("Offer", OPEN, 80),
               ("Hired", WON, 100), ("Rejected", LOST, 0)],
}


@dataclass
class Pipeline:
    id: UUID
    container_id: UUID
    name: str
    purpose: str = ""  # what it is for, such as sales, leads or hiring
    currency: str = ""  # of its cards' amounts
    archived: bool = False
    created_at: datetime | None = None


@dataclass
class Stage:
    id: UUID
    pipeline_id: UUID
    name: str
    position: int
    kind: str = OPEN
    odds: int = 0  # percent
    stale_days: int | None = None  # a card in it longer is stale


@dataclass
class Card:
    id: UUID
    container_id: UUID
    pipeline_id: UUID
    stage_id: UUID
    title: str
    status: str = OPEN  # the kind of its stage
    amount: Decimal | None = None
    odds: int | None = None  # its own; the stage's unless said
    close_on: date | None = None  # when it is expected to close
    owner_id: UUID | None = None
    subject_type: str = ""
    subject_id: str = ""
    source: str = ""  # where it came from, such as website or referral
    note: str = ""
    lost_reason: str = ""
    rank: float = 0.0  # its place in its stage, top first
    came_from_id: UUID | None = None  # the card it was promoted from
    went_to_id: UUID | None = None  # the card it was promoted to
    entered_at: datetime | None = None  # into its stage
    closed_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Move:
    id: UUID
    card_id: UUID
    from_stage_id: UUID | None
    to_stage_id: UUID
    by: UUID | None
    at: datetime
