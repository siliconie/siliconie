"""How versions' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Branch, Content, Edition, Entries, Item, Repository, Revision


class Repositories(Protocol):
    def get(self, repository_id: UUID, *, lock: bool = False) -> Repository | None: ...

    def about(self, place: UUID, subject_type: str, subject_id: str) -> list[Repository]: ...

    def page(self, place: UUID, kinds: list[str], status: str, after: str | None, limit: int) -> list[Repository]: ...

    def add(self, item: Repository) -> None: ...

    def save(self, item: Repository) -> None: ...

    def remove(self, repository_id: UUID) -> None:
        """The repository with everything in it."""


class Branches(Protocol):
    def get(self, branch_id: UUID) -> Branch | None: ...

    def named(self, repository_id: UUID, name: str) -> Branch | None:
        """The open branch with this name, whatever its capitals."""

    def page(self, repository_id: UUID, status: str, after: str | None, limit: int) -> list[Branch]: ...

    def count_open(self, repository_id: UUID) -> int: ...

    def add(self, item: Branch) -> None: ...

    def save(self, item: Branch) -> None: ...


class Items(Protocol):
    def types(self, repository_id: UUID, ids: list[UUID]) -> dict[UUID, str]: ...

    def repositories_of(self, ids: list[UUID]) -> dict[UUID, UUID]:
        """item -> its repository, for those that exist"""

    def add(self, items: list[Item]) -> None: ...


class Contents(Protocol):
    def get(self, content_id: UUID, *, lock: bool = False) -> Content | None: ...

    def many(self, ids: list[UUID]) -> dict[UUID, Content]: ...

    def owners(self, ids: list[UUID]) -> dict[UUID, UUID]:
        """Whose each content is: content -> item."""

    def titles(self, ids: list[UUID]) -> dict[UUID, str]: ...

    def same(self, pairs: list[tuple[UUID, str]]) -> dict[tuple[UUID, str], UUID]:
        """The contents already kept for (item, hash)."""

    def add(self, items: list[Content]) -> None: ...

    def save(self, item: Content) -> None: ...

    def files(self, repository_id: UUID) -> set[str]:
        """Every file its contents name."""

    def using(self, file_id: str) -> bool:
        """Does any content still name the file?"""


class Revisions(Protocol):
    def get(self, revision_id: UUID) -> Revision | None: ...

    def entries(self, revision_id: UUID) -> Entries: ...

    def add(self, item: Revision, entries: Entries) -> None:
        """Keep a revision and its tree."""

    def graph(self, repository_id: UUID, upto: int, limit: int) -> list[tuple[UUID, int, UUID | None, UUID | None]]:
        """(id, number, parent, merged), the newest first, from number ``upto`` down."""

    def history(self, repository_id: UUID, reach: list[tuple[UUID, int]], item: UUID | None, before: int | None,
                limit: int) -> list[Revision]:
        """The newest first, of those on each branch of ``reach`` up to its number; only the ones that changed
        ``item``, if given."""


class Editions(Protocol):
    def get(self, edition_id: UUID) -> Edition | None: ...

    def named(self, repository_id: UUID, name: str) -> Edition | None: ...

    def page(self, repository_id: UUID, after: str | None, limit: int) -> list[Edition]: ...

    def add(self, item: Edition) -> None: ...

    def remove(self, edition_id: UUID) -> None: ...


class People(Protocol):
    def saved(self, person: UUID) -> list[Revision]: ...

    def forget(self, person: UUID) -> int:
        """Take a person's id off everything they made."""
