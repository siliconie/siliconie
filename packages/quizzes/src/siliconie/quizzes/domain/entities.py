"""Quizzes: a quiz asks chosen questions, or a draw from a pool, from the place's question bank. A member makes an
attempt: answers are saved as they go, the attempt is submitted (or runs out of time), marked, and reviewed."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

DRAFT, OPEN, CLOSED = "draft", "open", "closed"
PRACTICE, EXAM, SURVEY = "practice", "exam", "survey"
MODES = (PRACTICE, EXAM, SURVEY)
AFTER_EACH, AFTER_SUBMIT, NEVER = "after_each", "after_submit", "never"
FEEDBACK = (AFTER_EACH, AFTER_SUBMIT, NEVER)
GOING, SUBMITTED, MARKED = "in_progress", "submitted", "marked"


@dataclass
class Quiz:
    id: UUID
    container_id: UUID
    title: str
    description: str = ""
    mode: str = EXAM  # practice: feedback as you go, tries unlimited; exam; survey: not marked
    items: list[dict[str, str]] = field(default_factory=list)  # [{question, points}] chosen questions
    pool_id: UUID | None = None  # or draw from a pool
    draw: int = 10
    shuffle: bool = True
    minutes: int | None = None  # time allowed for an attempt
    tries: int = 1  # attempts each person may make; 0 for any
    pass_percent: Decimal | None = None
    feedback: str = AFTER_SUBMIT
    show_answers: bool = True  # in the review, once submitted
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    status: str = DRAFT
    created_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Attempt:
    id: UUID
    quiz_id: UUID
    container_id: UUID
    person_id: UUID
    number: int = 1
    questions: list[dict[str, str]] = field(default_factory=list)  # [{question, points}] in the order asked
    status: str = GOING
    started_at: datetime | None = None
    deadline: datetime | None = None
    submitted_at: datetime | None = None
    ran_out: bool = False
    score: Decimal | None = None
    possible: Decimal = Decimal(0)
    percent: Decimal | None = None
    passed: bool | None = None


@dataclass
class Response:
    id: UUID
    attempt_id: UUID
    question_id: UUID
    value: dict = field(default_factory=dict)
    answered: bool = False
    correct: bool | None = None
    points: Decimal | None = None
    needs_marking: bool = False
    comment: str = ""
    marked_by: UUID | None = None
    at: datetime | None = None
