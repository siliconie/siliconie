"""What skills keeps.

A **skill** is in a place's catalogue: a name, a category and what it means. A person **holds** a skill at a
**level** from 1 (beginner) to 4 (expert); they may say so themselves, and staff may **verify** it. A **need** is
what a target asks for: a skill at least at a level, required or nice to have. Targets are records of other
packages that plug in ``skills.target``, such as positions, job openings or projects."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

LEVELS = {1: "beginner", 2: "intermediate", 3: "advanced", 4: "expert"}


@dataclass
class Skill:
    id: UUID
    container_id: UUID
    name: str
    category: str = ""
    description: str = ""
    archived: bool = False
    created_at: datetime | None = None


@dataclass
class Held:
    id: UUID
    container_id: UUID
    person_id: UUID
    skill_id: UUID
    level: int
    since: date | None = None
    evidence: str = ""
    verified_by: UUID | None = None
    verified_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass
class Need:
    id: UUID
    container_id: UUID
    target_type: str
    target_id: str
    skill_id: UUID
    level: int
    required: bool = True
