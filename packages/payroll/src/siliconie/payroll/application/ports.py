"""Payroll's ports: its store, and helpers."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Contract, Invalid, Mode, NotFound, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Deductions, PayTos, Payslips, Runs


@contract
class Store(Contract):
    """Where payroll keeps its records. Infrastructure brings the Django store."""

    name = "payroll.store"
    mode = Mode.ONE

    deductions: Deductions
    runs: Runs
    payslips: Payslips
    pay_to: PayTos


@contract
class Payouts(Contract):
    """Sending net pay, from a package that can (payments, with whichever provider the place's rules choose).
    ``start`` answers the payment's id and status; when it settles, the package calls ``payouts.settled``."""

    name = "payroll.payouts"
    mode = Mode.ONE

    def start(self, ctx: Any, amount: Decimal, currency: str, account: str, *, method: str, network: str,
              name: str, reference: str, description: str, person: UUID) -> dict[str, Any]:
        raise NotImplementedError


def payouts() -> Payouts | None:
    found = registry.active("payroll.payouts")
    return found[0] if found else None


def store() -> Store:
    return registry.one("payroll.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any, missing: str) -> UUID:
    try:
        return value if isinstance(value, UUID) else UUID(str(value))
    except ValueError:
        raise Refused(missing) from None


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        if exc.code.startswith("no_such_"):
            raise NotFound(code=exc.code) from None
        raise Conflict(code=exc.code) from None
