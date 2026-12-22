"""Hiring: a place opens a job, candidates apply, each application moves through the opening's stages, with
interviews scored by interviewers, until an offer is accepted and the candidate is hired, or it ends."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

APPLICATION = "hiring.application"

DRAFT, OPEN, ON_HOLD, FILLED, CLOSED = "draft", "open", "on_hold", "filled", "closed"
OPENING_STATUSES = (DRAFT, OPEN, ON_HOLD, FILLED, CLOSED)
STAGES = ["applied", "screening", "interview", "offer"]

ACTIVE, HIRED, REJECTED, WITHDRAWN = "active", "hired", "rejected", "withdrawn"
APPLICATION_STATUSES = (ACTIVE, HIRED, REJECTED, WITHDRAWN)

SCHEDULED, DONE, CANCELLED = "scheduled", "done", "cancelled"
INTERVIEW_STATUSES = (SCHEDULED, DONE, CANCELLED)
INTERVIEW_KINDS = ("phone", "video", "in_person", "test")
VERDICTS = ("strong_yes", "yes", "no", "strong_no")

SENT, ACCEPTED, DECLINED, EXPIRED = "sent", "accepted", "declined", "expired"
OFFER_STATUSES = (DRAFT, SENT, ACCEPTED, DECLINED, WITHDRAWN, EXPIRED)
EMPLOYMENT_TYPES = ("full_time", "part_time", "contract", "casual", "intern")  # as employment has them


@dataclass
class Opening:
    id: UUID
    container_id: UUID
    title: str
    position_id: UUID | None = None
    description: str = ""
    location: str = ""
    employment_type: str = "full_time"
    headcount: int = 1
    status: str = DRAFT
    public: bool = True  # listed for anyone to see and apply
    closes_on: date | None = None
    stages: list[str] = field(default_factory=lambda: list(STAGES))
    criteria: list[dict[str, Any]] = field(default_factory=list)  # an interview scorecard, for scoring
    questions: list[str] = field(default_factory=list)  # asked of everyone applying
    hiring_manager_id: UUID | None = None
    pay_min: Decimal | None = None
    pay_max: Decimal | None = None
    currency: str = ""
    created_at: datetime | None = None
    opened_at: datetime | None = None


@dataclass
class Candidate:
    id: UUID
    container_id: UUID
    name: str
    email: str = ""
    phone: str = ""
    person_id: UUID | None = None  # when they have an account
    source: str = ""  # where they came from: the jobs page, a referral, an agency...
    links: list[str] = field(default_factory=list)  # a CV, a portfolio, a profile
    note: str = ""
    created_at: datetime | None = None


@dataclass
class Application:
    id: UUID
    container_id: UUID
    opening_id: UUID
    candidate_id: UUID
    stage: str
    status: str = ACTIVE
    answers: list[dict[str, str]] = field(default_factory=list)  # [{"question", "answer"}]
    cover_note: str = ""
    reason: str = ""  # why it was rejected or withdrawn
    history: list[dict[str, Any]] = field(default_factory=list)  # [{"to", "by", "at", "note"}]
    applied_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass
class Interview:
    id: UUID
    container_id: UUID
    application_id: UUID
    starts_at: datetime
    ends_at: datetime
    kind: str = "in_person"
    where: str = ""
    interviewers: list[str] = field(default_factory=list)
    status: str = SCHEDULED
    sheet_id: UUID | None = None  # its scorecard, where scoring is installed
    score: Decimal | None = None
    feedback: list[dict[str, Any]] = field(default_factory=list)  # [{"by", "verdict", "note", "at"}]
    created_at: datetime | None = None


@dataclass
class Offer:
    id: UUID
    container_id: UUID
    application_id: UUID
    pay: Decimal
    currency: str
    start_on: date
    expires_on: date
    terms: str = ""
    status: str = DRAFT
    sent_at: datetime | None = None
    answered_at: datetime | None = None
    answer_note: str = ""
    created_by: UUID | None = None
    created_at: datetime | None = None
