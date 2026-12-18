"""Pricing's rules: what a rate's fields may be, and what a rate charges."""
from __future__ import annotations

import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

CENT = Decimal("0.01")
MAX_MONEY = Decimal("1000000000000")
MAX_SURCHARGES = 10
_SERVICE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def service(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 80 or not _SERVICE.match(value):
        raise Rejected("service", "invalid_service")
    return value


def money(value: Any, field: str, *, optional: bool = False) -> Decimal | None:
    if value in (None, ""):
        if optional:
            return None
        return e.ZERO
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or not e.ZERO <= found <= MAX_MONEY:
        raise Rejected(field, "invalid")
    return found.quantize(CENT, rounding=ROUND_HALF_UP)


def currency(value: Any) -> str:
    found = text(value, "currency", 3, required=True).upper()
    if not re.fullmatch(r"[A-Z]{3}", found):
        raise Rejected("currency", "invalid")
    return found


def eta_days(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 90:
        raise Rejected("eta_days", "invalid")
    return value


def surcharges(values: Any) -> list[dict[str, Any]]:
    """``[{"label": "Fuel", "amount": "1000"}, {"label": "Express", "percent": "20", "optional": true}]``: an
    optional surcharge is an extra charged only for a job that asks for it by its label (such as fragile goods or
    express delivery); the others are charged on every job."""
    if values in (None, ""):
        return []
    if not isinstance(values, list) or len(values) > MAX_SURCHARGES:
        raise Rejected("surcharges", "invalid_surcharge")
    found = []
    for v in values:
        if not isinstance(v, dict) or ("amount" in v) == ("percent" in v):
            raise Rejected("surcharges", "invalid_surcharge")
        label = text(v.get("label"), "surcharges", 60)
        if not label:
            raise Rejected("surcharges", "invalid_surcharge")
        key = "amount" if "amount" in v else "percent"
        number = money(v[key], "surcharges")
        if key == "percent" and number > 1000:
            raise Rejected("surcharges", "invalid_surcharge")
        if label.lower() in {f["label"].lower() for f in found}:
            raise Rejected("surcharges", "invalid_surcharge")
        found.append({"label": label, key: str(number), **({"optional": True} if v.get("optional") else {})})
    return found


def extras(rate: e.Rate, asked: Any) -> list[str]:
    """The optional surcharges asked for, by the rate's own labels. Refused naming one it does not offer."""
    if asked in (None, ""):
        return []
    if not isinstance(asked, (list, tuple)) or len(asked) > MAX_SURCHARGES:
        raise Rejected("extras", "invalid")
    offered = {s["label"].lower(): s["label"] for s in rate.surcharges if s.get("optional")}
    out = []
    for a in asked:
        found = offered.get(str(a).strip().lower())
        if found is None:
            raise Rejected("extras", "extra_not_offered")
        if found not in out:
            out.append(found)
    return out


def price(rate: e.Rate, weight_grams: int = 0, value: Decimal = e.ZERO, distance_km: float | None = None,
          extras: list[str] | tuple[str, ...] = ()) -> tuple[Decimal, list[dict[str, str]]]:
    """What the rate charges, and the lines it is made of. Optional surcharges count only when in ``extras``."""
    if rate.free_over is not None and value >= rate.free_over:
        return e.ZERO, [{"label": "free", "amount": "0.00"}]
    lines: list[tuple[str, Decimal]] = [("base", rate.base)]
    kilos = math.ceil(max(weight_grams, 0) / 1000)
    if rate.per_kg and kilos:
        lines.append(("weight", rate.per_kg * kilos))
    if rate.per_km and distance_km:
        lines.append(("distance", rate.per_km * Decimal(str(round(max(distance_km, 0.0), 1)))))
    subtotal = sum((a for _, a in lines), e.ZERO)
    for s in rate.surcharges:
        if s.get("optional") and s["label"] not in extras:
            continue
        amount = Decimal(s["amount"]) if "amount" in s else subtotal * Decimal(s["percent"]) / 100
        lines.append((s["label"], amount))
    total = sum((a for _, a in lines), e.ZERO)
    if total < rate.minimum:
        lines.append(("minimum", rate.minimum - total))
        total = rate.minimum
    total = total.quantize(CENT, rounding=ROUND_HALF_UP)
    return total, [{"label": k, "amount": str(a.quantize(CENT, rounding=ROUND_HALF_UP))} for k, a in lines]
