"""How forks' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Fork, Import, Offer, Sent


class Offers(Protocol):
    def get(self, repository_id: UUID) -> Offer | None: ...

    def put(self, item: Offer) -> None: ...


class Forks(Protocol):
    def get(self, key: UUID, *, lock: bool = False) -> Fork | None: ...

    def add(self, item: Fork) -> None: ...

    def copies(self, origin_id: UUID) -> int: ...

    def kinds(self, container_id: UUID) -> list[str]: ...

    def page(self, container_id: UUID, kinds: list[str], after: str | None, limit: int) -> list[Fork]:
        """Newest first."""

    def forget_repository(self, repository_id: UUID) -> None:
        """What is kept about a repository as a copy, and its offer. Copies of it stay."""


class Imports(Protocol):
    def of(self, fork_id: UUID) -> list[Import]:
        """Newest first."""

    def add(self, item: Import) -> None: ...


class Twins(Protocol):
    def ours(self, fork_id: UUID, what: str, theirs: list[UUID]) -> dict[UUID, UUID]:
        """theirs -> ours"""

    def theirs(self, fork_id: UUID, what: str, ours: list[UUID]) -> dict[UUID, UUID]:
        """ours -> theirs"""

    def add(self, fork_id: UUID, what: str, pairs: list[tuple[UUID, UUID]]) -> None:
        """(theirs, ours)"""


class Sents(Protocol):
    def get(self, key: UUID) -> Sent | None: ...

    def of(self, fork_id: UUID) -> list[Sent]:
        """Newest first."""

    def add(self, item: Sent) -> None: ...

    def save(self, item: Sent) -> None: ...


class People(Protocol):
    def export(self, person: UUID) -> list[dict]: ...

    def forget(self, person: UUID) -> int: ...
