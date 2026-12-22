"""What activities keeps.

An **activity** is something a place's staff did or will do: a call, a meeting, a visit, an email, a task, or a
note of what happened. It may be **about** a record another package keeps (a contact, a deal, a case, a job
opening): that package plugs in an ``activities.subject`` for its type, which says the record is in the place.
One member looks after it (its **owner**) and others may take part. An open one may have a time it is due, and a
reminder before; it is then **done**, with what came of it, or **cancelled**, saying why."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

CALL, MEETING, VISIT, EMAIL, MESSAGE, TASK, NOTE = "call", "meeting", "visit", "email", "message", "task", "note"
KINDS = (CALL, MEETING, VISIT, EMAIL, MESSAGE, TASK, NOTE)
OPEN, DONE, CANCELLED = "open", "done", "cancelled"
INBOUND, OUTBOUND = "in", "out"


@dataclass
class Activity:
    id: UUID
    container_id: UUID
    kind: str
    title: str
    notes: str = ""
    subject_type: str = ""  # what it is about, such as "contact"; empty for nothing in particular
    subject_id: str = ""
    owner_id: UUID | None = None
    people: list[UUID] = field(default_factory=list)  # other members taking part
    direction: str = ""  # a call, email or message: "in" or "out"
    due_at: datetime | None = None  # when it is due or takes place
    minutes: int | None = None  # how long, for a call, meeting or visit
    remind_minutes: int | None = None  # the owner is reminded this long before ``due_at``
    status: str = OPEN
    outcome: str = ""  # what came of it, or why it was cancelled
    done_at: datetime | None = None
    done_by: UUID | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
