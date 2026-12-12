"""Commerce's ports: its store; how orders are delivered (a ``Shipping`` plug-in, such as logistics); and small
helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotEntitled, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Carts, Lines, Orders, Refunds, Returns, Reviews


@contract
class Store(Contract):
    name = "commerce.store"
    mode = Mode.ONE

    carts: Carts
    orders: Orders
    lines: Lines
    refunds: Refunds
    returns: Returns
    reviews: Reviews


@contract
class Shipping(Contract):
    """Delivery for orders, plugged in by a package that carries things (logistics). Without one, orders are
    picked up. Report how a shipment moves with ``commerce.api.shipment_moved``."""

    name = "commerce.shipping"
    mode = Mode.ALL

    def quote(self, place: UUID, address: dict[str, Any], weight_grams: int, value: Decimal,
              currency: str) -> dict[str, Any] | None:
        """What delivering there costs: ``{"fee": Decimal, "eta_days": int | None}``, or None when the place does
        not deliver there."""
        raise NotImplementedError

    def ship(self, there: Context, order: dict[str, Any]) -> dict[str, Any]:
        """Send a paid order's goods: ``order`` has id, number, buyer, address, phone, lines (title, quantity),
        weight_grams, value, currency, fee and pickup_code (to give at the door). Answers ``{"shipment",
        "tracking_code"}``."""
        raise NotImplementedError

    def cancel(self, there: Context, shipment_id: str) -> bool:
        """Call a shipment off, if it has not left."""
        raise NotImplementedError


def store() -> Store:
    return registry.one("commerce.store")


def shipping() -> Shipping | None:
    found = registry.active("commerce.shipping")
    return found[0] if found else None


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def entitled(there: Context, operation: str = "commerce") -> bool:
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


def require_entitled(there: Context, operation: str = "commerce") -> None:
    if not entitled(there, operation):
        raise NotEntitled()


@contextmanager
def refusals() -> Iterator[None]:
    try:
        yield
    except Rejected as exc:
        raise Invalid(fields={exc.field: exc.code}) from None
    except Refused as exc:
        raise Conflict(code=exc.code) from None
