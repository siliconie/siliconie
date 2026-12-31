"""What payments need from the database. The infrastructure layer implements it."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from .entities import Payment
from .fees import FeeRule
from .ledger import Account, Entry, Posting


class Payments(Protocol):
    def add(self, p: Payment) -> None: ...
    def get(self, payment_id: UUID) -> Payment | None: ...
    def locked(self, payment_id: UUID) -> Payment | None:
        """The payment, locked until the transaction ends, so two answers cannot settle it twice."""
    def save(self, p: Payment) -> None: ...
    def by_provider_ref(self, provider: str, ref: str) -> list[Payment]: ...
    def purposes(self, most: int) -> list[str]: ...
    def page(self, container_id: UUID | None, before: str | None, limit: int, *, kind: str | None = None,
             status: str | None = None, purpose: str | None = None, reference: str | None = None,
             person: UUID | None = None, provider: str | None = None,
             method: str | None = None) -> list[Payment]:
        """A place's payments (every place's, for ``None``), newest first, with an id before ``before``."""
    def totals(self, since: datetime, currency: str | None = None) -> list[dict]:
        """From ``since`` on, by day, kind, status and currency: how many payments and their amount and fees, as
        ``{"day": date, "kind", "status", "currency", "count", "amount", "fee"}``."""
    def place_totals(self, container_id: UUID, since: datetime, until: datetime, test: bool = False) -> list[dict]:
        """A place's payments made from ``since`` until before ``until``, by kind, status and currency: how many
        and their amount and fees, as ``{"kind", "status", "currency", "count", "amount", "fee"}``."""
    def waiting(self, sent_before: datetime, limit: int) -> list[Payment]:
        """Payments still pending or sent that were made before ``sent_before``, oldest first."""
    def waiting_count(self, sent_before: datetime) -> int:
        """How many payments are still open that were made before ``sent_before``."""
    def refunds_of(self, payment_id: UUID) -> list[Payment]: ...
    def refunding(self, payment_id: UUID) -> Decimal:
        """How much open refunds of a charge are giving back."""
    def of_person(self, person_id: UUID, limit: int = 10000) -> list[Payment]: ...
    def forget_person(self, person_id: UUID) -> int:
        """Stop saying who paid or was paid, and hide their number."""


class Ledger(Protocol):
    def account(self, key: str) -> Account | None: ...
    def account_by_id(self, account_id: UUID) -> Account | None: ...
    def open(self, account: Account) -> Account:
        """Add the account, or answer the one already under its key (two at once still make one)."""
    def locked(self, account_ids: list[UUID]) -> dict[UUID, Account]:
        """The accounts, locked until the transaction ends, always in the same order so two postings cannot
        wait on each other."""
    def set_status(self, account_id: UUID, status: str) -> None: ...
    def accounts(self, *, kind: str | None = None, currency: str | None = None,
                 container_id: UUID | None = None, provider: str | None = None) -> list[Account]: ...
    def posting(self, key: str) -> Posting | None: ...
    def posting_by_id(self, posting_id: UUID) -> Posting | None: ...
    def write(self, posting: Posting, balances: dict[UUID, Decimal]) -> None:
        """Add the posting and its lines, and set the accounts' new balances, together."""
    def mark_reversed(self, posting_id: UUID, by: UUID) -> None: ...
    def postings(self, before: str | None, limit: int, *, account_id: UUID | None = None,
                 container_id: UUID | None = None, payment_id: UUID | None = None) -> list[Posting]:
        """Newest first, with an id before ``before``."""
    def lines_of(self, account_id: UUID, before: int | None, limit: int) -> list[Entry]:
        """An account's lines, newest first."""
    def unbalanced(self, limit: int) -> list[tuple[UUID, Decimal]]:
        """Postings whose lines do not add up to zero, with what they add up to."""
    def drifted(self, limit: int) -> list[tuple[UUID, Decimal, Decimal]]:
        """Accounts whose balance is not the sum of their lines: the balance and the sum."""
    def in_custody(self, container_id: UUID) -> bool: ...
    def set_custody(self, container_id: UUID, held: bool, by: UUID | None) -> None: ...
    def custody(self) -> list[UUID]: ...


class Fees(Protocol):
    def all(self, direction: str | None = None) -> list[FeeRule]: ...
    def get(self, rule_id: UUID) -> FeeRule | None: ...
    def put(self, rule: FeeRule) -> FeeRule:
        """Add the rule, or replace the one for the same direction, provider, method, currency and place."""
    def remove(self, rule_id: UUID) -> bool: ...


class SavedMethods(Protocol):
    """Ways of paying a person chose to keep (application.saved says when they may be kept)."""

    def remember(self, person: UUID, kind: str, account: str, *, network: str = "", provider: str = "",
                 token: str = "", label: str = "", prefer: bool = True) -> dict[str, Any]: ...
    def listing(self, person: UUID) -> list[dict[str, Any]]: ...
    def prefer(self, person: UUID, saved: UUID) -> dict[str, Any]: ...
    def remove(self, person: UUID, saved: UUID) -> None: ...
    def forget(self, person: UUID) -> int: ...
    def export(self, person: UUID) -> list[dict[str, Any]]: ...
