"""Logistics' rules: places and addresses, codes, zones and what delivery costs, and how a shipment moves."""
from __future__ import annotations

import math
import secrets
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Mapping

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_PLACE = ("label", "country", "region", "district", "ward", "street", "notes")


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


def place(value: Any, field: str, *, required: bool = True) -> dict[str, Any]:
    """An address: a name for it, country, region, district, ward, street, notes and a point on the map."""
    if not value:
        if required:
            raise Rejected(field, "required")
        return {}
    if not isinstance(value, Mapping):
        raise Rejected(field, "invalid")
    out: dict[str, Any] = {k: text(value[k], f"{field}.{k}", 200) for k in _PLACE if value.get(k)}
    for k, limit in (("lat", 90), ("lng", 180)):
        if value.get(k) not in (None, ""):
            try:
                found = float(value[k])
            except (TypeError, ValueError):
                raise Rejected(f"{field}.{k}", "invalid") from None
            if abs(found) > limit:
                raise Rejected(f"{field}.{k}", "invalid")
            out[k] = found
    if required and not (out.get("region") or out.get("district") or out.get("street")):
        raise Rejected(f"{field}.region", "required")
    return out


def public_place(value: Mapping[str, Any]) -> dict[str, Any]:
    """What anyone tracking a shipment may see of an address: its district and region."""
    return {k: value[k] for k in ("district", "region") if value.get(k)}


def tracking_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(10))


def delivery_code() -> str:
    return f"{secrets.randbelow(10_000):04d}"


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def zone_for(zones: list[e.Zone], to: Mapping[str, Any]) -> e.Zone | None:
    """The zone serving an address: one naming its district first, then one covering its whole region; the
    cheapest of those."""
    region, district = str(to.get("region") or ""), str(to.get("district") or "")
    exact, wide = [], []
    for z in zones:
        if not z.active or not any(_same(r, region) for r in z.regions):
            continue
        if z.districts and any(_same(d, district) for d in z.districts):
            exact.append(z)
        elif not z.districts:
            wide.append(z)
    found = exact or wide
    return min(found, key=lambda z: z.fee) if found else None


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
