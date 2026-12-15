"""How schedules' records are kept, as the application sees it."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from .entities import Departure, Hold, Timetable


class Timetables(Protocol):
    def get(self, timetable_id: UUID) -> Timetable | None: ...

    def add(self, item: Timetable) -> None: ...

    def save(self, item: Timetable) -> None: ...

    def of(self, container_id: UUID | None, service: str = "", *, public: bool = False) -> list[Timetable]:
        """Active timetables of a place, or with ``public`` and no place, every public one."""


class Departures(Protocol):
    def get(self, departure_id: UUID) -> Departure | None: ...

    def locked(self, departure_id: UUID) -> Departure | None: ...

    def ensure(self, item: Departure) -> None:
        """Keep the run unless its timetable already has one leaving then."""

    def add(self, item: Departure) -> None: ...

    def save(self, item: Departure) -> None: ...

    def between(self, start: datetime, end: datetime, *, place: UUID | None = None, service: str = "",
                public: bool = False) -> list[Departure]: ...


class Holds(Protocol):
    def get(self, hold_id: UUID) -> Hold | None: ...

    def add(self, item: Hold) -> None: ...

    def delete(self, hold_id: UUID) -> None: ...

    def of(self, departure_id: UUID) -> list[Hold]: ...
