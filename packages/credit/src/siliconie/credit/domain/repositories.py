"""How credit's records are kept, as the application sees it."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from .entities import Customer, Movement, Repayment


class Customers(Protocol):
    def get(self, customer_id: UUID) -> Customer | None: ...

    def locked(self, customer_id: UUID) -> Customer | None:
        """Held until the transaction ends. Whatever changes a balance starts here."""

    def add(self, c: Customer) -> None: ...

    def save(self, c: Customer) -> None: ...

    def of_person_in(self, container_id: UUID, person_id: UUID) -> Customer | None: ...

    def of_person(self, person_id: UUID, after: str | None, limit: int) -> list[Customer]: ...

    def page(self, container_id: UUID, *, search: str, closed: bool, after: str | None, limit: int
             ) -> list[Customer]: ...

    def owing(self, container_id: UUID, offset: int, limit: int) -> list[Customer]:
        """Those who owe, whoever has owed longest first."""

    def totals(self, container_id: UUID) -> dict[str, Any]:
        """``owed``, ``in_advance``, ``owing``, ``near_limit``, ``frozen``."""


class Movements(Protocol):
    def get(self, movement_id: UUID) -> Movement | None: ...

    def add(self, m: Movement) -> None: ...

    def undone(self, movement_id: UUID, by: UUID) -> None: ...

    def by_source(self, container_id: UUID, source: str, reference: str) -> Movement | None:
        """The charge made for a package's own record."""

    def by_payment(self, payment_id: UUID) -> Movement | None: ...

    def page(self, customer_id: UUID, before: str | None, limit: int) -> list[Movement]:
        """Newest first."""

    def owing_since(self, customer_id: UUID, balance: Decimal) -> datetime | None:
        """When the oldest part of ``balance`` was charged, as payments go to the oldest debt first."""


class Repayments(Protocol):
    def get(self, repayment_id: UUID) -> Repayment | None: ...

    def add(self, r: Repayment) -> None: ...

    def save(self, r: Repayment) -> None: ...

    def waiting(self, customer_id: UUID) -> list[Repayment]: ...


class People(Protocol):
    def export(self, person: UUID) -> dict[str, Any] | None: ...

    def forget(self, person: UUID) -> int: ...
