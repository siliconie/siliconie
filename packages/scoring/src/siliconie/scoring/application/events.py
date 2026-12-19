"""What scoring tells other packages. Scores are never in an event."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("scoring.sheet.opened")
class SheetOpened:
    sheet: UUID
    container: UUID
    subject_type: str
    subject_id: str
    scorers: list[UUID]


@event("scoring.scorer.submitted")
class ScorerSubmitted:
    """Someone handed in their scores; ``waiting`` more have not."""

    sheet: UUID
    container: UUID
    subject_type: str
    subject_id: str
    person: UUID
    waiting: int


@event("scoring.sheet.finished")
class SheetFinished:
    """Closed with a result, or cancelled."""

    sheet: UUID
    container: UUID
    subject_type: str
    subject_id: str
    status: str


EVENTS = [SheetOpened, ScorerSubmitted, SheetFinished]
