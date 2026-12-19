"""What the application needs from storage. Lookups answer None when there is nothing; pages answer up to ``limit``
records with an id greater than ``after``, in id order."""
from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import date
from typing import Protocol
from uuid import UUID

from .entities import Check, Kind, Record, Share


class Kinds(Protocol):
    def get(self, kind_id: UUID) -> Kind | None: ...
    def of(self, places: Sequence[UUID]) -> list[Kind]: ...
    def add(self, kind: Kind) -> None: ...
    def save(self, kind: Kind) -> None: ...


class Records(Protocol):
    def get(self, record_id: UUID) -> Record | None: ...
    def locked(self, record_id: UUID) -> Record | None: ...
    def many(self, ids: Collection[UUID]) -> list[Record]: ...
    def kept_by(self, place: UUID, after: str | None, limit: int, *, person: UUID | None = None,
                kind: UUID | None = None, until: date | None = None) -> list[Record]:
        """A place's, without people's own. ``until``: active ones that expire on or before that day."""

    def own_of(self, person: UUID, after: str | None, limit: int) -> list[Record]: ...
    def held(self, place: UUID | None, person: UUID | None, kinds: Collection[UUID]) -> list[Record]:
        """Active ones of these kinds: about the person, kept by the place, or by themself where ``place`` is None;
        about the place itself where ``person`` is None."""

    def about(self, person: UUID) -> list[Record]: ...
    def replacement(self, record_id: UUID) -> Record | None:
        """The active record that replaces this one."""

    def uses_file(self, file_id: UUID) -> bool: ...
    def add(self, record: Record) -> None: ...
    def save(self, record: Record) -> None: ...
    def remove(self, record_id: UUID) -> None:
        """With its shares and checks."""


class Shares(Protocol):
    def of(self, record_id: UUID) -> list[Share]:
        """Every one, ended ones too."""

    def live(self, record_id: UUID, place: UUID, owner: str = "", subject_id: str = "") -> Share | None: ...
    def given(self, place: UUID, owner: str, subject_id: str) -> list[Share]:
        """Live ones for one thing."""

    def page(self, place: UUID, after: str | None, limit: int) -> list[Share]:
        """Live ones the holders made directly."""

    def add(self, share: Share) -> None: ...
    def save(self, share: Share) -> None: ...


class Checks(Protocol):
    def of(self, records: Collection[UUID]) -> list[Check]:
        """The oldest first."""

    def by(self, person: UUID) -> list[Check]: ...
    def add(self, check: Check) -> None: ...
