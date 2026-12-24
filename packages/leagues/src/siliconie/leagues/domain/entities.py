"""Leagues: a competition a place runs between people or teams, for a while. In a game league, each entrant's best
score in a game from ``games`` during the league counts; in a match league, staff record matches between entrants
and the table counts wins, draws and goals. Entry can be free or paid. When the league ends, it is settled: places
are fixed (ties share one) and prizes go to the places they were set for."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

DRAFT, OPEN, SETTLED, CANCELLED = "draft", "open", "settled", "cancelled"
GAME, MATCHES = "game", "matches"
KINDS = (GAME, MATCHES)
PENDING, CONFIRMED, WITHDRAWN = "pending", "confirmed", "withdrawn"
SCHEDULED, PLAYED, CALLED_OFF = "scheduled", "played", "cancelled"
HOLD_MINUTES = 30  # an entry waits this long for its payment
MAX_PRIZES = 20


@dataclass
class League:
    id: UUID
    container_id: UUID
    title: str
    summary: str = ""
    kind: str = MATCHES
    game_id: UUID | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    max_entrants: int = 0  # 0: any
    fee: Decimal = Decimal("0")
    currency: str = "TZS"
    prizes: list[dict[str, Any]] = field(default_factory=list)  # [{place, title, xp}]
    win_points: int = 3
    draw_points: int = 1
    status: str = DRAFT
    created_by: UUID | None = None
    created_at: datetime | None = None
    settled_at: datetime | None = None


@dataclass
class Entry:
    id: UUID
    league_id: UUID
    container_id: UUID
    person_id: UUID
    name: str = ""  # the team's or player's name in the table
    status: str = PENDING
    amount: Decimal = Decimal("0")
    payment_id: UUID | None = None
    note: str = ""
    joined_at: datetime | None = None
    place: int | None = None
    prize: str = ""


@dataclass
class Match:
    id: UUID
    league_id: UUID
    container_id: UUID
    home_id: UUID
    away_id: UUID
    round: int = 1
    at: datetime | None = None
    home_score: int | None = None
    away_score: int | None = None
    status: str = SCHEDULED
