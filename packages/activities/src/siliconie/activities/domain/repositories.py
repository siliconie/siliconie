"""What the application needs from storage. Pages answer up to ``limit`` activities with an id greater than
``after``, in id order."""
from __future__ import annotations

from collections.abc import Collection
from datetime import datetime
from typing import Protocol
from uuid import UUID

from .entities import Activity


class Activities(Protocol):
    def get(self, activity_id: UUID) -> Activity | None: ...
    def locked(self, activity_id: UUID) -> Activity | None: ...
    def add(self, a: Activity) -> None: ...
    def save(self, a: Activity) -> None: ...

    def page(self, place: UUID, after: str | None, limit: int, *, subject_type: str = "", subject_id: str = "",
             owner: UUID | None = None, person: UUID | None = None, kind: str = "",
             statuses: Collection[str] = (), due_before: datetime | None = None,
             due_after: datetime | None = None) -> list[Activity]:
        """``person``: those they look after or take part in."""

    def of_subject(self, subject_type: str, subject_id: str) -> list[Activity]: ...
    def counts(self, place: UUID, owner: UUID | None, at: datetime) -> dict[str, int]:
        """Open, overdue, and due within a day."""

    def of_person(self, person: UUID) -> list[Activity]:
        """Those they made, look after or take part in."""
