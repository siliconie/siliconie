"""How tracking's records are kept, as the application sees it."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from .entities import Milestone, Position


class Milestones(Protocol):
    def add(self, item: Milestone) -> None: ...

    def of(self, subject_type: str, subject_id: str) -> list[Milestone]: ...

    def forget_person(self, person: UUID) -> int: ...


class Positions(Protocol):
    def add(self, item: Position) -> None: ...

    def latest(self, subject_type: str, subject_id: str) -> Position | None: ...

    def trail(self, subject_type: str, subject_id: str, limit: int) -> list[Position]: ...

    def prune(self, subject_type: str, subject_id: str, before: datetime) -> int: ...

    def by_person(self, person: UUID) -> list[Position]: ...

    def remove_person(self, person: UUID) -> int: ...
