"""What trades tells other packages."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("trades.trade.moved")
class Moved:
    """A trade reached a stage, was cancelled, or was disputed."""

    trade: UUID
    container: UUID
    reference: str
    title: str
    person: UUID
    made_by: UUID | None
    stage: str
    note: str



@event("trades.trade.recalled")
class Recalled:
    """The lot a trade's goods come from was recalled: its buyer and whoever set it up need to know."""

    trade: UUID
    container: UUID
    reference: str
    title: str
    person: UUID
    made_by: UUID | None
    code: str
    reason: str


EVENTS = [Moved, Recalled]
