"""Small groups inside a place. A group has a kind (cell, choir, youth...), may sit inside another (three deep at
most), and says how people join: open, by request, or only when added. Its members are leaders, assistants or
members. Leaders and assistants record its meetings: a headcount and, for members, who was there."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

OPEN, REQUEST, CLOSED = "open", "request", "closed"
JOINING = (OPEN, REQUEST, CLOSED)
ACTIVE, ARCHIVED = "active", "archived"
LEADER, ASSISTANT, MEMBER = "leader", "assistant", "member"
ROLES = (LEADER, ASSISTANT, MEMBER)
REQUESTED, LEFT, DECLINED = "requested", "left", "declined"
PRESENT, ABSENT, EXCUSED = "present", "absent", "excused"
MARKS = (PRESENT, ABSENT, EXCUSED)
MOST_DEPTH = 3
MOST_MEMBERS = 2000


@dataclass
class Group:
    id: UUID
    container_id: UUID
    name: str
    kind: str = ""
    parent_id: UUID | None = None
    description: str = ""
    meets: str = ""  # such as Wednesdays 18:00
    location: str = ""
    joining: str = REQUEST
    capacity: int | None = None
    status: str = ACTIVE
    created_at: datetime | None = None


@dataclass
class Member:
    id: UUID
    group_id: UUID
    container_id: UUID
    person_id: UUID
    role: str = MEMBER
    status: str = ACTIVE  # active, requested, left or declined
    joined_on: date | None = None
    left_on: date | None = None
    note: str = ""


@dataclass
class Meeting:
    id: UUID
    group_id: UUID
    container_id: UUID
    held_on: date
    title: str = ""
    location: str = ""
    adults: int | None = None
    children: int | None = None
    visitors: int | None = None
    notes: str = ""
    recorded_by: UUID | None = None
    created_at: datetime | None = None


@dataclass
class Attendance:
    id: UUID
    meeting_id: UUID
    person_id: UUID
    status: str = PRESENT
