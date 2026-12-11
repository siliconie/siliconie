"""What storage needs from the database. The infrastructure layer implements it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import File


class Files(Protocol):
    def add(self, f: File) -> None: ...
    def get(self, file_id: UUID) -> File | None: ...
    def save(self, f: File) -> None: ...
    def remove(self, file_id: UUID) -> None: ...
    def page(self, container_id: UUID, before: str | None, limit: int, *, created_by: UUID | None = None,
             purpose: str | None = None) -> list[File]:
        """A place's stored files, newest first, with an id before ``before``."""
    def of_person(self, person_id: UUID, limit: int = 10000) -> list[File]: ...
    def forget_person(self, person_id: UUID) -> int:
        """Stop saying who uploaded the files a person uploaded."""
