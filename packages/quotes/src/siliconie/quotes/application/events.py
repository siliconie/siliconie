"""What quotes tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("quotes.quote.changed")
class Changed:
    """A quote was sent, accepted, declined, paid, withdrawn, cancelled or ran out."""

    quote: UUID
    container: UUID
    number: str
    title: str
    person: UUID
    made_by: UUID | None
    status: str
    note: str


@event("quotes.quote.accepted")
class Accepted:
    """For packages that fulfil accepted quotes."""

    quote: UUID
    container: UUID
    person: UUID
    total: str
    currency: str


EVENTS = [Changed, Accepted]
