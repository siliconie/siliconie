"""How wallet's records are kept, as the application sees it."""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from .entities import Movement, TopUp, Wallet, Withdrawal


class Wallets(Protocol):
    def get(self, wallet_id: UUID) -> Wallet | None: ...

    def locked(self, wallet_id: UUID) -> Wallet | None:
        """Held until the transaction ends. Whatever moves a wallet's money starts here."""

    def of(self, person_id: UUID, currency: str) -> Wallet | None: ...

    def ensure(self, person_id: UUID, currency: str, make: Wallet) -> Wallet:
        """The person's wallet in the currency, made from ``make`` the first time, even when asked twice at once."""

    def save(self, w: Wallet) -> None: ...

    def of_person(self, person_id: UUID) -> list[Wallet]: ...


class Movements(Protocol):
    def add(self, m: Movement) -> None: ...

    def by_payment(self, payment_id: UUID) -> Movement | None: ...

    def page(self, wallet_id: UUID, before: str | None, limit: int) -> list[Movement]:
        """Newest first."""


class TopUps(Protocol):
    def get(self, top_up_id: UUID) -> TopUp | None: ...

    def locked(self, top_up_id: UUID) -> TopUp | None: ...

    def add(self, t: TopUp) -> None: ...

    def save(self, t: TopUp) -> None: ...

    def waiting(self, wallet_id: UUID) -> list[TopUp]: ...

    def waiting_total(self, wallet_id: UUID) -> Decimal: ...


class Withdrawals(Protocol):
    def get(self, withdrawal_id: UUID) -> Withdrawal | None: ...

    def locked(self, withdrawal_id: UUID) -> Withdrawal | None: ...

    def add(self, w: Withdrawal) -> None: ...

    def save(self, w: Withdrawal) -> None: ...


class People(Protocol):
    def export(self, person: UUID) -> dict[str, Any] | None: ...
