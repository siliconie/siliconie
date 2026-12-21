"""How shares are kept, as the application sees it."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID

from .entities import Share


class Shares(Protocol):
    def get(self, share_id: UUID, *, lock: bool = False) -> Share | None: ...

    def by_hash(self, token_hash: str) -> Share | None: ...

    def add(self, item: Share) -> None: ...

    def save(self, item: Share) -> None:
        """Everything but how often it was opened."""

    def opened(self, share_id: UUID, now: datetime) -> None:
        """Count one opening."""

    def hold(self, key: tuple[str, str]) -> None:
        """Until the transaction ends, nobody else shares this thing or takes a share of it back."""

    def live(self, key: tuple[str, str], now: datetime) -> int: ...

    def of(self, key: tuple[str, str], *, status: str, now: datetime, after: str | None, limit: int
           ) -> list[Share]: ...

    def by(self, person: UUID, place: UUID, *, status: str, now: datetime, after: str | None, limit: int
           ) -> list[Share]:
        """Those a person made in a place."""

    def within(self, place: UUID, *, status: str, now: datetime, after: str | None, limit: int) -> list[Share]:
        """Every share of a place's things."""

    def forget(self, key: tuple[str, str]) -> int: ...

    def forget_within(self, type_: str, within: str) -> int: ...


class People(Protocol):
    def export(self, person: UUID) -> list[dict]: ...

    def forget(self, person: UUID) -> int: ...
