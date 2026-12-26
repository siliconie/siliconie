"""Checklists, inspections against them, and actions. A checklist lists what to check; an inspection copies it when
it starts, so changing the checklist later never changes what was inspected. Each answer passes, fails or doesn't
apply; the score is the weight of what passed over the weight of what applied. A failed item can become an action
with an owner and a date; whoever did the action never verifies it."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

KINDS = ("safety", "quality", "hygiene", "vehicle", "environment", "handover", "other")
OPEN, SUBMITTED = "open", "submitted"
PASS, FAIL, NA = "pass", "fail", "na"
TODO, DONE, VERIFIED = "open", "done", "verified"


@dataclass
class Checklist:
    id: UUID
    container_id: UUID
    name: str
    kind: str = "safety"
    items: list = field(default_factory=list)  # [{"key", "section", "question", "weight", "critical", "guidance"}]
    pass_mark: int = 80  # percent
    version: int = 1
    active: bool = True
    created_at: datetime | None = None


@dataclass
class Inspection:
    id: UUID
    container_id: UUID
    number: str
    checklist_id: UUID
    checklist_name: str
    version: int
    kind: str
    items: list  # the checklist's items as they were, each with "answer", "note", "photos"
    pass_mark: int
    subject: str = ""  # what was inspected: "Block B scaffolding", "Truck T 123 ABC"
    about: dict = field(default_factory=dict)  # {"kind", "id"} of a record in another package, when there is one
    inspector_id: UUID | None = None
    status: str = OPEN
    score: float | None = None
    passed: bool | None = None
    critical_failed: int = 0
    started_at: datetime | None = None
    submitted_at: datetime | None = None
    notes: str = ""


@dataclass
class Action:
    id: UUID
    container_id: UUID
    inspection_id: UUID
    item_key: str
    title: str
    critical: bool = False
    owner_id: UUID | None = None
    due_on: date | None = None
    status: str = TODO
    done_by: UUID | None = None
    done_at: datetime | None = None
    done_note: str = ""
    verified_by: UUID | None = None
    verified_at: datetime | None = None
    created_at: datetime | None = None
