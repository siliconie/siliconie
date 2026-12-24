"""What a task is: a piece of work in a place, perhaps within something (a project, a case, an event) and a group
there (a milestone), with people doing it, a checklist, tasks under it, tasks it waits on, and time spent."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

TODO, DOING, REVIEW, DONE, CANCELLED = "todo", "doing", "review", "done", "cancelled"
STATUSES = (TODO, DOING, REVIEW, DONE, CANCELLED)
OPEN = (TODO, DOING, REVIEW)
LOW, MEDIUM, HIGH, URGENT = "low", "medium", "high", "urgent"
PRIORITIES = (LOW, MEDIUM, HIGH, URGENT)
MOST_ASSIGNEES, MOST_ITEMS, MOST_TAGS, MOST_DEPTH = 10, 50, 10, 3


@dataclass
class Task:
    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    scope_kind: str = ""  # what it is part of, as the package that keeps it names it ("projects.project")
    scope_id: UUID | None = None
    group_id: UUID | None = None  # a section within it (a milestone)
    parent_id: UUID | None = None
    status: str = TODO
    priority: str = MEDIUM
    assignees: list[UUID] = field(default_factory=list)
    start_on: date | None = None
    due_on: date | None = None
    checklist: list[dict[str, Any]] = field(default_factory=list)  # [{"id", "text", "done"}]
    tags: list[str] = field(default_factory=list)
    estimate_hours: Decimal | None = None
    position: int = 0  # order within its column on a board
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    completed_at: datetime | None = None


@dataclass
class Link:
    """``task`` waits on ``needs``: it can't be done before ``needs`` is."""

    id: UUID
    task_id: UUID
    needs_id: UUID


@dataclass
class Entry:
    """Time someone spent on a task."""

    id: UUID
    container_id: UUID
    task_id: UUID
    person_id: UUID
    on: date
    minutes: int
    note: str = ""
    billable: bool = False
    created_at: datetime | None = None
