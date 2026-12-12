"""Commerce's rules: quantities, how a kind of item is fulfilled, how orders and lines move, addresses, codes,
returns and ratings."""
from __future__ import annotations

import secrets
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Mapping

from . import entities as e
from .errors import Refused, Rejected

MAX_CART = 50
MAX_QUANTITY = Decimal("1000")
CENT = Decimal("0.01")
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_ORDER_MOVES = {(e.PLACED, "pay"): e.PAID, (e.PLACED, "cancel"): e.CANCELLED, (e.PAID, "cancel"): e.CANCELLED,
                (e.PAID, "fulfil"): e.FULFILLED}
_LINE_MOVES = {
    (e.PENDING, "start"): e.IN_PROGRESS, (e.PENDING, "ready"): e.READY, (e.IN_PROGRESS, "ready"): e.READY,
    (e.PENDING, "complete"): e.COMPLETED, (e.IN_PROGRESS, "complete"): e.COMPLETED,
    (e.READY, "complete"): e.COMPLETED, (e.PENDING, "fail"): e.FAILED, (e.IN_PROGRESS, "fail"): e.FAILED,
    (e.READY, "fail"): e.FAILED, (e.FAILED, "retry"): e.PENDING, (e.IN_PROGRESS, "start"): e.IN_PROGRESS,
}


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split()) if limit <= 300 else str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def quantity(value: Any, field: str = "quantity") -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, "invalid_quantity")
    try:
        found = Decimal(str(value if value not in (None, "") else "x"))
    except InvalidOperation:
        raise Rejected(field, "invalid_quantity") from None
    if not found.is_finite() or found <= 0 or found > MAX_QUANTITY or found.as_tuple().exponent < -3:
        raise Rejected(field, "invalid_quantity")
    return found


def fulfilment(kind: str) -> str:
    """How an item of this kind reaches the buyer: digital goods are handed over, services are done, anything else
    is carried."""
    if kind == "digital":
        return e.DIGITAL
    if kind == "service":
        return e.SERVICE
    return e.PHYSICAL


def move_order(status: str, step: str) -> str:
    try:
        return _ORDER_MOVES[(status, step)]
    except KeyError:
        raise Refused(f"order_not_{'open' if status in (e.CANCELLED, e.FULFILLED) else 'ready'}") from None


def move_line(status: str, step: str) -> str:
    try:
        return _LINE_MOVES[(status, step)]
    except KeyError:
        raise Refused("line_cannot_" + step) from None


def code(length: int = 8) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def pickup_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def address(value: Any) -> dict[str, Any]:
    """Where to deliver: a name for it, region, district, ward, street, notes and a point on the map."""
    if not isinstance(value, Mapping) or not value:
        raise Rejected("address", "required")
    out: dict[str, Any] = {}
    for k in ("label", "country", "region", "district", "ward", "street", "notes"):
        if value.get(k):
            out[k] = text(value[k], f"address.{k}", 200)
    for k, limit in (("lat", 90), ("lng", 180)):
        if value.get(k) not in (None, ""):
            try:
                found = float(value[k])
            except (TypeError, ValueError):
                raise Rejected(f"address.{k}", "invalid") from None
            if abs(found) > limit:
                raise Rejected(f"address.{k}", "invalid")
            out[k] = found
    if not (out.get("region") or out.get("district") or out.get("street")):
        raise Rejected("address.region", "required")
    return out


def rating(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
        raise Rejected("rating", "invalid_rating")
    return value


def returnable(line: e.OrderLine, wanted: Decimal) -> None:
    if line.status != e.COMPLETED:
        raise Refused("line_not_completed")
    if line.fulfilment == e.SERVICE:
        raise Refused("services_not_returned")
    if wanted > line.quantity - line.returned:
        raise Rejected("quantity", "more_than_bought")
