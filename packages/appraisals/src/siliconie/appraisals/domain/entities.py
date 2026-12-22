"""Appraisals: a cycle reviews people over a period, each by themselves, their manager and peers; feedback can be
given any time; and an improvement plan sets what someone must do by a day."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

DRAFT, OPEN, CLOSED = "draft", "open", "closed"
CYCLE_STATUSES = (DRAFT, OPEN, CLOSED)

SELF, MANAGER, PEER = "self", "manager", "peer"
KINDS = (SELF, MANAGER, PEER)

PENDING, SUBMITTED = "pending", "submitted"
REVIEW_STATUSES = (PENDING, SUBMITTED)

RATING, TEXT = "rating", "text"
QUESTION_KINDS = (RATING, TEXT)

PRAISE, SUGGESTION = "praise", "suggestion"
FEEDBACK_KINDS = (PRAISE, SUGGESTION)

ACTIVE, PASSED, EXTENDED, FAILED, CANCELLED = "active", "passed", "extended", "failed", "cancelled"
PLAN_STATUSES = (ACTIVE, PASSED, EXTENDED, FAILED, CANCELLED)
PLAN_ENDS = (PASSED, EXTENDED, FAILED, CANCELLED)

QUESTIONS = [{"key": "overall", "text": "How well did they do overall?", "kind": RATING},
             {"key": "strengths", "text": "What went well?", "kind": TEXT},
             {"key": "improve", "text": "What should they do better or differently?", "kind": TEXT}]


@dataclass
class Cycle:
    id: UUID
    container_id: UUID
    name: str
    start_on: date
    end_on: date
    due_on: date
    status: str = DRAFT
    kinds: list[str] = field(default_factory=lambda: [SELF, MANAGER])
    questions: list[dict[str, Any]] = field(default_factory=lambda: [dict(q) for q in QUESTIONS])
    scale: int = 5
    people: list[str] = field(default_factory=list)  # whom it reviews; none: everyone on the staff
    created_at: datetime | None = None
    opened_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass
class Review:
    id: UUID
    cycle_id: UUID
    container_id: UUID
    person_id: UUID  # who is reviewed
    kind: str
    reviewer_id: UUID | None = None  # none: a manager review nobody was found for yet
    status: str = PENDING
    answers: dict[str, Any] = field(default_factory=dict)
    rating: Decimal | None = None
    goals: list[dict[str, Any]] = field(default_factory=list)  # their goals in the period, as they stood
    submitted_at: datetime | None = None
    response: str = ""  # what the person said back to their manager's review
    acknowledged_at: datetime | None = None


@dataclass
class Feedback:
    id: UUID
    container_id: UUID
    from_id: UUID
    to_id: UUID
    kind: str
    text: str
    to_manager: bool = False  # their manager sees it too
    created_at: datetime | None = None


@dataclass
class Plan:
    id: UUID
    container_id: UUID
    person_id: UUID
    manager_id: UUID | None
    reason: str
    start_on: date
    end_on: date
    items: list[dict[str, Any]] = field(default_factory=list)  # [{"text", "done"}]
    status: str = ACTIVE
    outcome: str = ""
    acknowledged_at: datetime | None = None
    created_by: UUID | None = None
    created_at: datetime | None = None
    closed_at: datetime | None = None
