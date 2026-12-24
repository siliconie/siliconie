"""What a project is: a piece of work a place takes on, with a team, milestones, the risks and issues it watches,
and a budget it spends against. Its tasks live in tasks."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

KIND = "projects.project"  # how tasks names a project

PLANNING, ACTIVE, ON_HOLD, COMPLETED, CANCELLED = "planning", "active", "on_hold", "completed", "cancelled"
STATUSES = (PLANNING, ACTIVE, ON_HOLD, COMPLETED, CANCELLED)
CLOSED = (COMPLETED, CANCELLED)
LOW, MEDIUM, HIGH = "low", "medium", "high"
LEVELS = (LOW, MEDIUM, HIGH)
LEAD, MEMBER, VIEWER = "lead", "member", "viewer"
ROLES = (LEAD, MEMBER, VIEWER)
OPEN, REACHED, MISSED = "open", "reached", "missed"
MILESTONE_STATUSES = (OPEN, REACHED, MISSED)
RISK, ISSUE = "risk", "issue"
WATCHING, HANDLING, RESOLVED = "open", "handling", "resolved"
RISK_STATUSES = (WATCHING, HANDLING, RESOLVED)
MOST_MEMBERS, MOST_MILESTONES = 200, 50


@dataclass
class Project:
    id: UUID
    container_id: UUID
    name: str
    code: str = ""
    description: str = ""
    goals: str = ""
    status: str = PLANNING
    priority: str = MEDIUM
    start_on: date | None = None
    end_on: date | None = None
    budget: Decimal | None = None
    currency: str = "TZS"
    created_by: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass
class Member:
    id: UUID
    project_id: UUID
    person_id: UUID
    role: str = MEMBER
    added_at: datetime | None = None


@dataclass
class Milestone:
    id: UUID
    project_id: UUID
    title: str
    due_on: date | None = None
    status: str = OPEN
    position: int = 0
    reached_at: datetime | None = None


@dataclass
class Risk:
    """A risk to watch, or an issue already happening."""

    id: UUID
    project_id: UUID
    kind: str
    title: str
    description: str = ""
    impact: str = MEDIUM
    likelihood: str = ""  # risks only
    status: str = WATCHING
    plan: str = ""
    owner_id: UUID | None = None
    raised_by: UUID | None = None
    raised_at: datetime | None = None
    resolved_at: datetime | None = None


@dataclass
class Cost:
    id: UUID
    project_id: UUID
    description: str
    amount: Decimal
    on: date
    category: str = ""
    by: UUID | None = None
    created_at: datetime | None = None
