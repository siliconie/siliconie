"""Achievements: people earn XP for what they do in a place (a finished quiz, a lesson done); XP makes levels; doing
something every day makes a streak; badges are given by hand or earned by a rule. XP never becomes money or
points (those are in rewards)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from uuid import UUID

MANUAL, XP, LEVEL, STREAK, COUNT = "manual", "xp", "level", "streak", "count"
RULES = (MANUAL, XP, LEVEL, STREAK, COUNT)


@dataclass
class Badge:
    id: UUID
    container_id: UUID
    code: str
    name: str
    description: str = ""
    icon: str = ""  # an emoji or a picture's address
    rule: str = MANUAL  # manual; xp, level or streak of at least `value`; count: `value` awards for `reason`
    value: int = 0
    reason: str = ""
    active: bool = True


@dataclass
class Progress:
    id: UUID
    container_id: UUID
    person_id: UUID
    xp: int = 0
    level: int = 1
    streak: int = 0
    best_streak: int = 0
    last_day: date | None = None
    counts: dict = field(default_factory=dict)  # {reason: how many}


@dataclass
class Award:
    id: UUID
    container_id: UUID
    person_id: UUID
    xp: int
    reason: str
    key: str  # one award per key, so the same thing never counts twice
    at: datetime | None = None
    by: UUID | None = None


@dataclass
class Earned:
    id: UUID
    container_id: UUID
    badge_id: UUID
    person_id: UUID
    at: datetime | None = None
    by: UUID | None = None
    note: str = ""
