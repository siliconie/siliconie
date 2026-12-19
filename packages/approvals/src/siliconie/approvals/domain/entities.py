"""What approvals keeps: flows, requests and decisions."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

WAITING, APPROVED, REJECTED, WITHDRAWN = "waiting", "approved", "rejected", "withdrawn"
STATUSES = (WAITING, APPROVED, REJECTED, WITHDRAWN)
APPROVE, REJECT = "approve", "reject"

MAX_STEPS, MAX_ROLES, MAX_PEOPLE, MAX_NEEDED = 10, 20, 50, 20


@dataclass
class Step:
    """Who may decide, and how many of them must agree."""

    title: str
    roles: list[str] = field(default_factory=list)
    people: list[UUID] = field(default_factory=list)
    needed: int = 1
    above: Decimal | None = None  # only needed when the amount is more than this; None for always


@dataclass
class Flow:
    """The steps for one kind of thing in a place, and the places inside it. No steps: no approval is needed."""

    id: UUID
    container_id: UUID
    subject_type: str
    steps: list[Step] = field(default_factory=list)
    currency: str = ""  # what the steps' amounts are in
    fixed: bool = False  # places inside cannot set their own
    updated_by: UUID | None = None
    updated_at: datetime | None = None


@dataclass
class Request:
    id: UUID
    container_id: UUID
    subject_type: str
    subject_id: str
    title: str
    fingerprint: str  # what was asked about; a change since stops the approval
    steps: list[Step]  # as they were when it was asked; none when no approval was needed
    amount: Decimal | None = None
    currency: str = ""
    status: str = WAITING
    current: int = 0  # the index of the step it waits at
    barred: list[UUID] = field(default_factory=list)  # who asked, who was involved, and who has decided
    asked_by: UUID | None = None
    note: str = ""
    created_at: datetime | None = None
    step_since: datetime | None = None
    finished_at: datetime | None = None

    @property
    def step(self) -> Step | None:
        return self.steps[self.current] if self.status == WAITING and self.current < len(self.steps) else None


@dataclass
class Decision:
    id: UUID
    request_id: UUID
    container_id: UUID
    person_id: UUID
    step: int  # the step's index
    answer: str  # approve or reject
    note: str = ""
    created_at: datetime | None = None
