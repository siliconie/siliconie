"""How links' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Link


class Links(Protocol):
    def get(self, link_id: UUID, *, lock: bool = False) -> Link | None: ...

    def add(self, item: Link) -> None: ...

    def save(self, item: Link) -> None: ...

    def remove(self, link_id: UUID) -> None: ...

    def of(self, key: tuple[str, str], *, kinds: list[str], statuses: list[str], after: str | None,
           limit: int) -> list[Link]:
        """Links that go from or to the thing, in id order, after ``after``."""

    def around(self, keys: list[tuple[str, str]], *, kinds: list[str], statuses: list[str], limit: int
               ) -> list[Link]:
        """Links that go from or to any of the things, at most ``limit``."""

    def pairs(self, kind: str, key: tuple[str, str]) -> list[tuple[tuple[str, str], tuple[str, str]]]:
        """(from, to) of the kind's links, not rejected, that go from or to the thing."""

    def onward(self, kind: str, keys: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """Where the kind's links, not rejected, go from these things."""

    def count_from(self, key: tuple[str, str]) -> int:
        """Links, not rejected, that go from the thing."""

    def forget(self, key: tuple[str, str]) -> int:
        """Every link from or to the thing."""

    def forget_within(self, type_: str, within: str) -> int:
        """Every link from or to a thing of the type that is part of ``within``."""


class People(Protocol):
    def export(self, person: UUID) -> list[dict]: ...

    def forget(self, person: UUID) -> int: ...
