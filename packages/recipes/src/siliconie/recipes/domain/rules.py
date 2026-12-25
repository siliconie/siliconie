"""Recipe rules: checking ingredient lines and working out cost, margin and price."""
from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from .errors import Rejected

CENT = Decimal("0.01")


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def number(value: Any, name: str, places: str = "0.01") -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal(places))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("1000000000"):
        raise Rejected(name, "out_of_range")
    return out


def lines(value: Any, most: int) -> list[dict]:
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > most:
        raise Rejected("lines", "too_many_ingredients")
    out = []
    for x in value:
        if not isinstance(x, dict):
            raise Rejected("lines", "invalid_ingredient")
        out.append({"name": text(x.get("name"), "lines", 120, needed=True),
                    "quantity": str(number(x.get("quantity", 1), "lines", "0.001")),
                    "unit": text(x.get("unit"), "lines", 20),
                    "unit_cost": str(number(x.get("unit_cost", 0), "lines"))})
    return out


def line_cost(x: dict) -> Decimal:
    return (Decimal(x["quantity"]) * Decimal(x["unit_cost"])).quantize(CENT, rounding=ROUND_HALF_UP)


def costing(lines_: list[dict], portions: int, price: Decimal) -> dict[str, Decimal | None]:
    total = sum((line_cost(x) for x in lines_), Decimal("0.00"))
    portion = (total / Decimal(max(portions, 1))).quantize(CENT, rounding=ROUND_HALF_UP)
    margin = price - portion
    pct = (margin * 100 / price).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if price > 0 else None
    return {"cost": total, "portion_cost": portion, "margin": margin, "margin_percent": pct}


def price_for(portion_cost: Decimal, margin_percent: Decimal, round_to: Decimal) -> Decimal:
    """The price that keeps ``margin_percent`` of it as margin, rounded up to ``round_to``."""
    if not Decimal("0") <= margin_percent < Decimal("100"):
        raise Rejected("margin", "invalid_target_margin")
    raw = portion_cost * 100 / (100 - margin_percent)
    if round_to <= 0:
        return raw.quantize(CENT, rounding=ROUND_CEILING)
    return ((raw / round_to).to_integral_value(rounding=ROUND_CEILING) * round_to).quantize(CENT)
