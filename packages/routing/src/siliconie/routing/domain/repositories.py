"""How routing's records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Trip


class Trips(Protocol):
    def get(self, trip_id: UUID) -> Trip | None:
        """The trip with its stops in order."""

    def locked(self, trip_id: UUID) -> Trip | None: ...

    def add(self, item: Trip) -> None:
        """The trip and its stops."""

    def save(self, item: Trip) -> None:
        """The trip, and its stops as they now are (stops no longer on it go)."""

    def page(self, container_id: UUID, status: str, after: str | None, limit: int) -> list[Trip]: ...

    def of_crew(self, crew_ids: list[UUID]) -> list[Trip]:
        """Their trips not over, soonest first."""

    def with_subject(self, container_id: UUID, subject_type: str, subject_id: str) -> list[Trip]:
        """Trips not over with a stop for this subject."""
