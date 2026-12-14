"""Logistics' rules: codes, what delivery costs in a zone, and how a shipment moves. Addresses, and which zone
covers one, are geo's."""
from __future__ import annotations

import math
import secrets
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def money(value: Any, field: str, *, optional: bool = False) -> Decimal | None:
    if optional and value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_amount") from None
    if not found.is_finite() or found < 0 or found.as_tuple().exponent < -2:
        raise Rejected(field, "invalid_amount")
    return found.quantize(CENT)


def mode(value: Any) -> str:
    if value not in e.MODES:
        raise Rejected("mode", "invalid_mode")
    return value


def modes(values: Any) -> list[str]:
    if not isinstance(values, list):
        raise Rejected("modes", "invalid_mode")
    return sorted({mode(v) for v in values})


def names(values: Any, field: str) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > 200:
        raise Rejected(field, "invalid")
    return sorted({text(v, field, 100) for v in values if text(v, field, 100)})


def tracking_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(10))


def delivery_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def cost(zone: e.Zone, weight_grams: int, value: Decimal) -> Decimal:
    """The zone's fee, plus its rate for each kilogram begun, unless the goods are worth enough to go free."""
    if zone.free_over is not None and value >= zone.free_over:
        return e.ZERO
    kilos = math.ceil(max(weight_grams, 0) / 1000)
    return (zone.fee + zone.per_kg * kilos).quantize(CENT, rounding=ROUND_HALF_UP)


def can_cancel(status: str) -> bool:
    """Only before the goods are picked up."""
    return status in (e.UNASSIGNED, e.OFFERED, e.ASSIGNED, e.FAILED)


def move(status: str, to: str) -> str:
    """A driver's step: forward only, from assigned to picked up, on its way and delivered; failed ends any step
    with a driver."""
    if status not in e.LIVE:
        raise Refused("shipment_not_with_driver")
    if to == e.FAILED:
        return to
    if to not in (e.PICKED_UP, e.IN_TRANSIT, e.DELIVERED) or e.PROGRESS[to] <= e.PROGRESS[status]:
        raise Refused("shipment_cannot_go_back")
    if to == e.DELIVERED and status == e.ASSIGNED:
        raise Refused("shipment_not_picked_up")
    return to


def check_proof(shipment: e.Shipment, code: str, received_by: str, file: Any) -> None:
    """Delivered means the recipient's code matched, when one is asked for, and someone is named or a picture
    was taken."""
    if shipment.code_required and code.strip() != shipment.delivery_code:
        raise Refused("wrong_delivery_code")
    if not received_by and not file:
        raise Rejected("received_by", "required")
