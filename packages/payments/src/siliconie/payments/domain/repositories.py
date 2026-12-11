"""What payments need from the database. The infrastructure layer implements it."""
from __future__ import annotations

from decimal import Decimal
from typing import Protocol
from uuid import UUID

from .entities import Payment


class Payments(Protocol):
    def add(self, p: Payment) -> None: ...
    def get(self, payment_id: UUID) -> Payment | None: ...
    def locked(self, payment_id: UUID) -> Payment | None:
        """The payment, locked until the transaction ends, so two answers cannot settle it twice."""
    def save(self, p: Payment) -> None: ...
    def by_provider_ref(self, provider: str, ref: str) -> list[Payment]: ...
    def page(self, container_id: UUID, before: str | None, limit: int, *, kind: str | None = None,
             status: str | None = None, purpose: str | None = None, reference: str | None = None,
             person: UUID | None = None) -> list[Payment]:
        """A place's payments, newest first, with an id before ``before``."""
    def refunds_of(self, payment_id: UUID) -> list[Payment]: ...
    def refunding(self, payment_id: UUID) -> Decimal:
        """How much open refunds of a charge are giving back."""
    def of_person(self, person_id: UUID, limit: int = 10000) -> list[Payment]: ...
    def forget_person(self, person_id: UUID) -> int:
        """Stop saying who paid or was paid, and hide their number."""
