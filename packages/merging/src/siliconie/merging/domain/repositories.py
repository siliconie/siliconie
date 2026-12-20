"""How merging's records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Picked


class Picks(Protocol):
    def of(self, repository_id: UUID) -> list[Picked]:
        """Oldest first."""

    def add(self, item: Picked) -> None: ...

    def forget(self, repository_id: UUID) -> None: ...
