"""How pos's records are kept, as the application sees it."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from .entities import Sale


class Sales(Protocol):
    def get(self, sale_id: UUID) -> Sale | None: ...

    def locked(self, sale_id: UUID) -> Sale | None:
        """Held until the transaction ends."""

    def add(self, s: Sale) -> None:
        """Gives it the place's next receipt number."""

    def save(self, s: Sale) -> None: ...

    def hold(self, container_id: UUID, reference: str) -> None:
        """Until the transaction ends, nobody else makes a sale with this till reference."""

    def by_reference(self, container_id: UUID, reference: str) -> Sale | None: ...

    def by_payment(self, payment_id: UUID) -> Sale | None: ...

    def page(self, container_id: UUID, *, status: str, method: str, cashier: UUID | None, since: datetime | None,
             after: str | None, limit: int) -> list[Sale]: ...

    def summary(self, container_id: UUID, start: datetime, end: datetime, zone: str) -> list[dict[str, Any]]:
        """Sales done or voided from ``start`` to before ``end``, counted and added up by the day where the place is,
        the cashier, the way of paying and whether voided."""


class People(Protocol):
    def export(self, person: UUID) -> dict[str, Any] | None: ...

    def forget(self, person: UUID) -> int: ...
