"""Logistics' ports: its store and small helpers the use cases share."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Contract, Invalid, Mode, NotEntitled, contract, registry

from ..domain.errors import Refused, Rejected
from ..domain.repositories import Carriers, Drivers, Shipments, Vehicles, Zones


@contract
class Store(Contract):
    name = "logistics.store"
    mode = Mode.ONE

    carriers: Carriers
    zones: Zones
    drivers: Drivers
    vehicles: Vehicles
    shipments: Shipments


def store() -> Store:
    return registry.one("logistics.store")


def now() -> datetime:
    return datetime.now(timezone.utc)


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(str(value))


def entitled(there: Context, operation: str = "logistics") -> bool:
    return all(judge.entitled(there, operation) is not False for judge in registry.active("kernel.entitlements"))


def require_entitled(there: Context, operation: str = "logistics") -> None:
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


SHIPMENT = "logistics.shipment"  # the type tracking follows
DELIVERY = "logistics.delivery"  # the pricing service a carrier's zones are rates of
