"""Customs' rules: HS codes, rates, lines, and duties (on the customs value: goods, freight and insurance)."""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

_COUNTRY = re.compile(r"^[A-Z]{2}$")
CENT = Decimal("0.01")


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def hs_code(value: Any, field: str = "hs_code", *, shortest: int = 4) -> str:
    """Digits only: ``0901.11.00`` is ``09011100``."""
    found = re.sub(r"[ .]", "", str(value or ""))
    if not found.isdigit() or not shortest <= len(found) <= 10:
        raise Rejected(field, "invalid_hs_code")
    return found


def money(value: Any, field: str) -> Decimal:
    if isinstance(value, bool):
        raise Rejected(field, "invalid")
    try:
        found = Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid") from None
    if not found.is_finite() or found < 0 or found >= Decimal("100000000000000"):
        raise Rejected(field, "invalid")
    return found.quantize(CENT)


def rate(value: Any, field: str) -> Decimal:
    try:
        found = Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_rate") from None
    if isinstance(value, bool) or not found.is_finite() or not 0 <= found <= 1000:
        raise Rejected(field, "invalid_rate")
    return found.quantize(Decimal("0.001"))


def direction(value: Any) -> str:
    if value not in (e.IMPORT, e.EXPORT):
        raise Rejected("direction", "invalid_customs_direction")
    return value


def lines(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list) or not values or len(values) > 200:
        raise Rejected("lines", "required")
    found = []
    for x in values:
        if not isinstance(x, dict):
            raise Rejected("lines", "invalid")
        origin = str(x.get("origin") or "").upper()
        if not _COUNTRY.match(origin):
            raise Rejected("lines.origin", "invalid_country")
        quantity = money(x.get("quantity") or 1, "lines.quantity")
        found.append({"hs_code": hs_code(x.get("hs_code"), "lines.hs_code"),
                      "description": text(x.get("description"), "lines.description", 300, required=True),
                      "origin": origin, "quantity": str(quantity),
                      "value": str(money(x.get("value"), "lines.value"))})
    return found


def rate_for(code: str, rates: list[e.Rate]) -> e.Rate | None:
    """The rate with the longest prefix of the code."""
    best = [r for r in rates if code.startswith(r.hs_prefix)]
    return max(best, key=lambda r: len(r.hs_prefix)) if best else None


def _cut(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def duties(d: e.Declaration, rates: list[e.Rate]) -> dict[str, str] | None:
    """Freight and insurance are shared over the lines by value. On each line: duty on its customs value, excise
    on that plus duty, VAT on all three. Exports pay nothing here. None when a code has no rate."""
    goods = sum((Decimal(x["value"]) for x in d.lines), e.ZERO)
    extra = d.freight + d.insurance
    totals = {"customs_value": e.ZERO, "duty": e.ZERO, "excise": e.ZERO, "vat": e.ZERO}
    for x in d.lines:
        value = Decimal(x["value"])
        base = value + (extra * value / goods if goods else e.ZERO)
        totals["customs_value"] += base
        if d.direction == e.EXPORT:
            continue
        r = rate_for(x["hs_code"], rates)
        if r is None:
            return None
        duty = base * r.duty / 100
        excise = (base + duty) * r.excise / 100
        vat = (base + duty + excise) * r.vat / 100
        totals["duty"] += duty
        totals["excise"] += excise
        totals["vat"] += vat
    out = {k: _cut(v) for k, v in totals.items()}
    out["total"] = out["duty"] + out["excise"] + out["vat"]
    return {k: str(v) for k, v in out.items()}
