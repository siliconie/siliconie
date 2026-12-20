"""How proposals' records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Acceptance, Credit, Proposal, Review


class Proposals(Protocol):
    def get(self, key: UUID, *, lock: bool = False) -> Proposal | None: ...

    def number(self, repository_id: UUID) -> int:
        """The repository's next number, never given twice."""

    def live_on(self, branch_id: UUID) -> Proposal | None:
        """The unfinished proposal of a branch's work."""

    def kinds(self, container_id: UUID) -> list[str]:
        """The kinds of repository with proposals in a place."""

    def page(self, container_id: UUID, kinds: list[str], repository_id: UUID | None, statuses: list[str],
             author: UUID | None, drafts_of: UUID | None, after: str | None, limit: int) -> list[Proposal]:
        """Newest first. ``drafts_of`` leaves out everybody else's drafts."""

    def add(self, item: Proposal) -> bool:
        """False when the branch has an unfinished one."""

    def save(self, item: Proposal) -> None: ...

    def forget_repository(self, repository_id: UUID) -> None: ...


class Reviews(Protocol):
    def of(self, proposal_id: UUID) -> list[Review]:
        """Oldest first."""

    def add(self, item: Review) -> None: ...


class Acceptances(Protocol):
    def of(self, proposal_id: UUID) -> list[Acceptance]: ...

    def add(self, item: Acceptance) -> None: ...


class Credits(Protocol):
    def of(self, repository_id: UUID, revision_id: UUID | None, after: str | None, limit: int) -> list[Credit]:
        """Newest first."""

    def add(self, items: list[Credit]) -> None: ...


class People(Protocol):
    def export(self, person: UUID) -> list[dict]: ...

    def forget(self, person: UUID) -> int: ...
