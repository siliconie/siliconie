"""What cases keeps.

A **case** is something a place has to deal with and close: a customer's complaint, a support request, a staff
grievance, a fault. It has a number in its place (#1, #2…), a **priority**, a **category** the place names, and the
member who handles it. It may be **about** a record another package keeps (a contact, an order, an employee), which
plugs in a ``cases.subject``, and it may have been **raised by** a person, staff or not.

It moves from ``new`` through ``open`` and ``pending`` (waiting on someone else) to ``resolved`` and ``closed``, and
can be opened again. Each priority has two **targets**: to respond by (taken out of ``new``) and to resolve by. A
target missed is kept, and the case is **escalated**: its level goes up and the people to escalate to are told.
A **confidential** case is seen only by its handler, the person who raised it, and staff allowed to see
confidential cases. **Notes** are the staff's own; a conversation with the person who raised it is a thread."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

CASE = "case"  # the type other packages name a case by
CONTACT_FORM = "contact_form"
LOW, MEDIUM, HIGH, URGENT = "low", "medium", "high", "urgent"
PRIORITIES = (LOW, MEDIUM, HIGH, URGENT)
NEW, OPEN, PENDING, RESOLVED, CLOSED = "new", "open", "pending", "resolved", "closed"
STATUSES = (NEW, OPEN, PENDING, RESOLVED, CLOSED)
MOVES = {NEW: (OPEN, PENDING, RESOLVED), OPEN: (PENDING, RESOLVED), PENDING: (OPEN, RESOLVED),
         RESOLVED: (CLOSED, OPEN), CLOSED: (OPEN,)}
DONE = (RESOLVED, CLOSED)
RESPOND, RESOLVE = "respond", "resolve"


@dataclass
class Case:
    id: UUID
    container_id: UUID
    number: int
    title: str
    description: str = ""
    category: str = ""
    priority: str = MEDIUM
    status: str = NEW
    confidential: bool = False
    subject_type: str = ""
    subject_id: str = ""
    raised_by: UUID | None = None
    assignee_id: UUID | None = None
    respond_by: datetime | None = None
    resolve_by: datetime | None = None
    responded_at: datetime | None = None
    resolved_at: datetime | None = None
    closed_at: datetime | None = None
    respond_missed_at: datetime | None = None
    resolve_missed_at: datetime | None = None
    level: int = 0  # how many times it was escalated
    resolution: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    contact: dict[str, str] = field(default_factory=dict)  # name, email, phone, company of who wrote in
    channel: str = ""  # how it came in: "contact_form", or empty when raised inside


@dataclass
class Note:
    id: UUID
    case_id: UUID
    author_id: UUID | None
    text: str
    kind: str = "note"  # note, or what the case records by itself: status, assigned, escalated, missed
    created_at: datetime | None = None
