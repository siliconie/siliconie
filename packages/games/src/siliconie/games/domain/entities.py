"""Games: a game is a run of questions from the question bank, one at a time, against the clock. A right answer
scores the game's points (part of them for a partly right answer), with a bonus for answering fast; a wrong or late
answer costs a life, and a player with no lives left is out. Each finished run counts towards the best scores."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

DRAFT, OPEN, CLOSED = "draft", "open", "closed"
PLAYING, FINISHED, OUT = "playing", "finished", "out"
GRACE_SECONDS = 2  # for the time an answer takes to arrive


@dataclass
class Game:
    id: UUID
    container_id: UUID
    title: str
    summary: str = ""
    picture: str = ""
    items: list[str] = field(default_factory=list)  # chosen questions, or ...
    pool_id: UUID | None = None  # ... a pool to draw from
    count: int = 10  # questions in a run
    seconds: int = 20  # for each question; 0: no clock
    lives: int = 3  # wrong answers before a player is out; 0: no lives, play to the end
    points: int = 100  # for a right answer
    speed_bonus: bool = True  # up to half as much again for answering fast
    plays: int = 0  # runs each person may play; 0: any
    status: str = DRAFT
    created_by: UUID | None = None
    created_at: datetime | None = None
    opened_at: datetime | None = None


@dataclass
class Run:
    id: UUID
    game_id: UUID
    container_id: UUID
    person_id: UUID
    questions: list[str] = field(default_factory=list)
    answers: list[dict[str, Any]] = field(default_factory=list)
    index: int = 0
    lives_left: int | None = None
    score: int = 0
    correct: int = 0
    status: str = PLAYING
    started_at: datetime | None = None
    asked_at: datetime | None = None
    finished_at: datetime | None = None
    seconds_taken: int = 0
