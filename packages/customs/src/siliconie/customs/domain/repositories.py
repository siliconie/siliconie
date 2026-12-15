"""How customs' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Declaration, Rate


class Rates(Protocol):
    def of(self, container_id: UUID) -> list[Rate]: ...

    def put(self, item: Rate) -> Rate:
        """Keep the rate for its prefix, replacing the one there was."""

    def remove(self, container_id: UUID, hs_prefix: str) -> bool: ...


class Declarations(Protocol):
    def get(self, declaration_id: UUID) -> Declaration | None: ...

    def locked(self, declaration_id: UUID) -> Declaration | None: ...

    def add(self, item: Declaration) -> None: ...

    def save(self, item: Declaration) -> None: ...

    def of_agent(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[Declaration]: ...

    def of_client(self, place: UUID, status: str, after: UUID | None, limit: int) -> list[Declaration]: ...
