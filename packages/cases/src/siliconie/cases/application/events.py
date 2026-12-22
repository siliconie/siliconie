"""What cases tells other packages. Descriptions, notes and resolutions are never in an event."""
from __future__ import annotations

from uuid import UUID

from siliconie.kernel import event


@event("cases.case.opened")
class CaseOpened:
    case: UUID
    container: UUID
    number: int
    priority: str
    confidential: bool
    subject_type: str
    subject_id: str


@event("cases.case.moved")
class CaseMoved:
    """Its status changed."""

    case: UUID
    container: UUID
    before: str
    status: str


@event("cases.case.assigned")
class CaseAssigned:
    case: UUID
    container: UUID
    assignee: UUID | None
    by: UUID | None


@event("cases.case.escalated")
class CaseEscalated:
    """By somebody, or because a target was missed (``missed`` names it: respond or resolve)."""

    case: UUID
    container: UUID
    level: int
    missed: str


EVENTS = [CaseOpened, CaseMoved, CaseAssigned, CaseEscalated]
