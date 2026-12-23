"""What the application needs from storage."""
from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol
from uuid import UUID

from .entities import Document


class Documents(Protocol):
    def put(self, x: Document) -> None: ...
    def remove(self, type_: str, source_id: str) -> int: ...
    def replace(self, place: UUID, type_: str, docs: Iterable[Document]) -> int: ...
    def matching(self, place: UUID, terms: list[str], types: list[str], public_only: bool,
                 limit: int) -> list[Document]: ...
    def counts(self, place: UUID) -> dict[str, int]: ...
