"""What billing needs from the database. The infrastructure layer implements it."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from .entities import Instalment, Invoice, Payment


class Invoices(Protocol):
    def add(self, inv: Invoice) -> None: ...
    def get(self, invoice_id: UUID) -> Invoice | None: ...
    def locked(self, invoice_id: UUID) -> Invoice | None: ...
    def save(self, inv: Invoice) -> None: ...
    def delete(self, invoice_id: UUID) -> None: ...
    def by_token(self, token: str) -> Invoice | None: ...
    def page(self, container_id: UUID, before: str | None, limit: int, *, status: str = "",
             customer: UUID | None = None, source_type: str = "", source_id: str = "") -> list[Invoice]:
        """Newest first."""
    def of_customer(self, person: UUID, before: str | None, limit: int) -> list[Invoice]:
        """Issued ones (not drafts) to a person, newest first."""
    def of_place(self, place: UUID, before: str | None, limit: int, *, unpaid: bool = False) -> list[Invoice]:
        """Issued ones (not drafts) to a place, newest first; with ``unpaid``, only those still open."""
    def next_number(self, container_id: UUID, year: int) -> int:
        """The next number of the year in the place, counted under a lock."""
    def totals(self, container_id: UUID, today: date) -> dict[str, dict[str, Decimal | int]]:
        """By currency: what open invoices are owed (``outstanding``), what of it is overdue (``overdue``), and how
        many invoices are open (``open``)."""
    def all_of(self, person: UUID) -> list[Invoice]:
        """Every invoice to a person, drafts too."""


class Instalments(Protocol):
    def of(self, invoice_id: UUID) -> list[Instalment]:
        """In order."""
    def get(self, instalment_id: UUID) -> Instalment | None: ...
    def replace(self, invoice_id: UUID, items: list[Instalment]) -> None: ...
    def save(self, i: Instalment) -> None: ...


class Payments(Protocol):
    def add(self, p: Payment) -> None: ...
    def get(self, payment_id: UUID) -> Payment | None: ...
    def locked(self, payment_id: UUID) -> Payment | None: ...
    def save(self, p: Payment) -> None: ...
    def of(self, invoice_id: UUID) -> list[Payment]:
        """Oldest first."""
    def counted_since(self, container_id: UUID, since: date) -> dict[str, Decimal]:
        """By currency: what counted payments received since a day bring."""
    def all_by(self, person: UUID) -> list[Payment]:
        """Payments a person paid or reported."""
