"""What the application needs from storage. Pages answer up to ``limit`` contacts with an id greater than
``after``, in id order."""
from __future__ import annotations

from collections.abc import Collection
from typing import Protocol
from uuid import UUID

from .entities import Contact


class Contacts(Protocol):
    def get(self, contact_id: UUID) -> Contact | None: ...
    def locked(self, contact_id: UUID) -> Contact | None: ...
    def many(self, ids: Collection[UUID]) -> list[Contact]: ...
    def add(self, c: Contact) -> None: ...
    def save(self, c: Contact) -> None: ...

    def page(self, place: UUID, after: str | None, limit: int, *, text: str = "", kind: str = "", tag: str = "",
             organisation: UUID | None = None, owner: UUID | None = None, archived: bool = False) -> list[Contact]:
        """Contacts of a place; ``text`` matches part of a name, email address or phone number."""

    def matching(self, place: UUID, *, emails: Collection[str] = (), phones: Collection[str] = (),
                 name: str = "", person: UUID | None = None) -> list[Contact]:
        """Contacts of a place, not merged away, that share an email address, a phone number, the account or the
        exact name (in any case)."""

    def people_of(self, organisation: UUID) -> list[Contact]: ...
    def tags(self, place: UUID) -> dict[str, int]: ...
    def of_person(self, person: UUID) -> list[Contact]: ...
