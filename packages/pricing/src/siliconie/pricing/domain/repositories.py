"""How pricing's records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Rate


class Rates(Protocol):
    def get(self, rate_id: UUID) -> Rate | None: ...

    def add(self, item: Rate) -> None: ...

    def save(self, item: Rate) -> None: ...

    def delete(self, rate_id: UUID) -> None: ...

    def of(self, container_id: UUID, service: str = "") -> list[Rate]: ...
