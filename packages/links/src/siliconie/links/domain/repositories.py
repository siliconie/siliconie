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

    def between(self, keys: list[tuple[str, str]], *, kinds: list[str], statuses: list[str], limit: int
                ) -> list[Link]:
        """Links with both ends among the things, at most ``limit``."""

    def hold(self, kind: str, keys: list[tuple[str, str]], *, whole: bool = False) -> None:
        """Until the transaction ends, nobody else makes or accepts links of the kind that touch these things;
        ``whole``: none of the kind at all, for kinds whose links may not come back round."""

    def standing(self, kind: str, source: tuple[str, str], target: tuple[str, str]) -> str:
        """The status of the kind's link from one to the other, or "" when there is none that was not rejected."""

    def onward(self, kind: str, keys: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """Where the kind's links that stand go from these things."""

    def count_from(self, key: tuple[str, str], status: str) -> int:
        """Links with the status that go from the thing."""

    def forget(self, key: tuple[str, str]) -> int:
        """Every link from or to the thing."""

    def forget_within(self, type_: str, within: str) -> int:
        """Every link from or to a thing of the type that is part of ``within``."""


class People(Protocol):
    def export(self, person: UUID) -> list[dict]: ...

    def forget(self, person: UUID) -> int: ...
