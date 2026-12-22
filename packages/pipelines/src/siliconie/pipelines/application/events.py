"""What pipelines tells other packages. Amounts are in events, notes are not."""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from siliconie.kernel import event


@event("pipelines.card.created")
class CardCreated:
    card: UUID
    container: UUID
    pipeline: UUID
    stage: UUID
    subject_type: str
    subject_id: str


@event("pipelines.card.moved")
class CardMoved:
    """Into another stage. ``status`` is open, won or lost."""

    card: UUID
    container: UUID
    pipeline: UUID
    before: UUID
    stage: UUID
    status: str
    amount: Decimal | None


@event("pipelines.card.assigned")
class CardAssigned:
    card: UUID
    container: UUID
    owner: UUID | None
    by: UUID | None


@event("pipelines.card.promoted")
class CardPromoted:
    """Won in its pipeline and gone on in another, as a lead becoming a deal."""

    card: UUID
    container: UUID
    to: UUID


EVENTS = [CardCreated, CardMoved, CardAssigned, CardPromoted]
