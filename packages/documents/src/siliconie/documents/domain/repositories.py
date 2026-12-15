"""How documents' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Document


class Documents(Protocol):
    def get(self, document_id: UUID) -> Document | None: ...

    def add(self, item: Document) -> None: ...

    def save(self, item: Document) -> None: ...

    def about(self, container_id: UUID | None, subject_type: str, subject_id: str) -> list[Document]: ...

    def page(self, container_id: UUID, kind: str, after: str | None, limit: int) -> list[Document]: ...


class Sequences(Protocol):
    def next(self, container_id: UUID, prefix: str, year: int) -> int:
        """The next number for the place, prefix and year, taken for good (safe when two ask at once)."""
