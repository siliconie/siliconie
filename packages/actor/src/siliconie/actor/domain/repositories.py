"""What actor needs from the database. The infrastructure layer implements it."""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol
from uuid import UUID

from .entities import Actor, Organisation


class Actors(Protocol):
    def add(self, actor: Actor) -> None:
        """Raises Refused("actor_exists") when the id is taken."""
    def get(self, actor_id: UUID) -> Actor | None: ...
    def locked(self, actor_id: UUID) -> Actor | None: ...
    def many(self, actor_ids: Iterable[UUID]) -> list[Actor]: ...
    def save(self, actor: Actor) -> None: ...
    def page(self, before: str | None, limit: int, *, kinds: list[str] | None = None,
             status: str = "") -> list[Actor]:
        """Newest first."""
    def search(self, text: str, limit: int, *, kinds: list[str] | None = None) -> list[Actor]:
        """Active actors whose name contains ``text`` or whose handle starts with it; handles first."""
    def ids(self, *, kinds: list[str] | None = None, status: str = "", text: str = "") -> Iterable[UUID]:
        """Every actor's id that matches: of these kinds, in this status, whose name contains ``text`` or whose
        handle starts with it. Any status, unlike search. May be lazy, read once when iterated, so a store on the
        same database can use it inside its own query."""


class Handles(Protocol):
    def owner(self, handle: str) -> UUID | None: ...
    def of(self, actor_id: UUID) -> str | None: ...
    def of_many(self, actor_ids: Iterable[UUID]) -> dict[UUID, str]: ...
    def claim(self, handle: str, actor_id: UUID, at: datetime) -> bool:
        """Give the actor this handle in place of any it had. False when another actor holds it."""
    def release(self, actor_id: UUID) -> None: ...


class Organisations(Protocol):
    def add(self, org: Organisation) -> None:
        """Raises Refused("already_represented") when another organisation stands for the same thing."""
    def get(self, actor_id: UUID) -> Organisation | None: ...
    def many(self, actor_ids: Iterable[UUID]) -> list[Organisation]: ...
    def find(self, represents_kind: str, represents: str) -> Organisation | None: ...
    def remove(self, actor_id: UUID) -> None: ...


class Savepoints(Protocol):
    def savepoint(self) -> AbstractContextManager[None]:
        """Undo what is written inside it, and only that, if it raises."""
