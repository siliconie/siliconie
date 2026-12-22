"""Attendance's records: a person's day at work, overtime they ask to be paid, and timesheets for a period."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

PRESENT, LATE, HALF_DAY, ABSENT = "present", "late", "half_day", "absent"
DAY_STATUSES = (PRESENT, LATE, HALF_DAY, ABSENT)
SELF, STAFF = "self", "staff"

PENDING, APPROVED, REJECTED, CANCELLED = "pending", "approved", "rejected", "cancelled"
OVERTIME_STATUSES = (PENDING, APPROVED, REJECTED, CANCELLED)
ACTIVE = (PENDING, APPROVED)

DRAFT, SUBMITTED = "draft", "submitted"
SHEET_STATUSES = (DRAFT, SUBMITTED, APPROVED, REJECTED)
HELD = (SUBMITTED, APPROVED)  # a sheet in these keeps its days from changing


@dataclass
class Day:
    id: UUID
    container_id: UUID
    person_id: UUID
    day: date
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    break_minutes: int = 0
    status: str = PRESENT
    late_minutes: int = 0
    source: str = SELF  # self: they checked in; staff: recorded for them
    where_in: str = ""
    where_out: str = ""
    note: str = ""
    sheet_id: UUID | None = None  # the timesheet holding it, while one does
    changed_by: UUID | None = None


@dataclass
class Overtime:
    id: UUID
    container_id: UUID
    person_id: UUID
    day: date
    minutes: int
    reason: str = ""
    status: str = PENDING
    approver_id: UUID | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    decision_note: str = ""
    created_at: datetime | None = None


@dataclass
class Sheet:
    id: UUID
    container_id: UUID
    person_id: UUID
    start_on: date
    end_on: date
    status: str = DRAFT
    minutes: int = 0
    overtime_minutes: int = 0
    days_worked: int = 0
    days_late: int = 0
    days_absent: int = 0
    days_off: int = 0
    approver_id: UUID | None = None
    submitted_at: datetime | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    decision_note: str = ""
    created_at: datetime | None = None
