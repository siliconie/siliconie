"""How settlement's records are kept, as the application sees it."""
from __future__ import annotations

from typing import Protocol
from uuid import UUID

from .entities import Entry, Payout


class Entries(Protocol):
    def add(self, item: Entry) -> bool:
        """Keep it, unless one of the same kind is already kept for its source; whether it was kept."""

    def open_between(self, a: UUID, b: UUID, currency: str) -> list[Entry]: ...

    def open_of(self, place: UUID) -> list[Entry]:
        """Entries not yet paid out with the place on either side."""

    def of_source(self, source_type: str, source_id: str) -> list[Entry]: ...

    def delete(self, entry_id: UUID) -> None: ...

    def attach(self, entry_ids: list[UUID], payout_id: UUID | None) -> None: ...

    def page(self, place: UUID, other: UUID | None, after: str | None, limit: int) -> list[Entry]: ...


class Payouts(Protocol):
    def get(self, payout_id: UUID) -> Payout | None: ...

    def by_payment(self, payment_id: UUID) -> Payout | None: ...

    def add(self, item: Payout) -> None: ...

    def save(self, item: Payout) -> None: ...

    def page(self, place: UUID, after: str | None, limit: int) -> list[Payout]: ...
