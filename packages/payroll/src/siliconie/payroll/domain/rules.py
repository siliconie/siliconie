"""Working out pay, free of storage."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected


def money(value: Any, field: str) -> Decimal:
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_pay_amount") from None
    if not out.is_finite() or out < 0 or out != out.quantize(e.CENT):
        raise Rejected(field, "invalid_pay_amount")
    return out


def percent(value: Any, field: str = "rate") -> Decimal:
    out = money(value, field)
    if out > 100:
        raise Rejected(field, "invalid_pay_percent")
    return out


def bands(value: Any) -> list[dict[str, str]]:
    """Ascending thresholds: each band's rate applies to the part of the basis above ``over``, up to the next."""
    if not isinstance(value, list) or not value or len(value) > 20:
        raise Rejected("bands", "invalid_bands")
    out, last = [], None
    for b in value:
        if not isinstance(b, Mapping):
            raise Rejected("bands", "invalid_bands")
        over, rate = money(b.get("over", "0"), "bands"), percent(b.get("rate", "0"), "bands")
        if last is not None and over <= last:
            raise Rejected("bands", "invalid_bands")
        last = over
        out.append({"over": str(over), "rate": str(rate)})
    return out


def banded(basis: Decimal, table: Iterable[Mapping[str, Any]]) -> Decimal:
    rows = [(Decimal(str(b["over"])), Decimal(str(b["rate"]))) for b in table]
    total = Decimal("0")
    for i, (over, rate) in enumerate(rows):
        if basis <= over:
            break
        top = rows[i + 1][0] if i + 1 < len(rows) else basis
        total += (min(basis, top) - over) * rate / 100
    return total.quantize(e.CENT)


def one(rule: e.Deduction, basis: Decimal) -> Decimal:
    if rule.kind == e.PERCENT:
        return (basis * (rule.rate or 0) / 100).quantize(e.CENT)
    if rule.kind == e.FIXED:
        return min(rule.amount or Decimal("0"), basis) if not rule.employer else (rule.amount or Decimal("0"))
    return banded(basis, rule.bands)


def slip(earnings: list[dict[str, Any]], rules_: list[e.Deduction]) -> dict[str, Any]:
    """A payslip's lines and totals: earnings, then what comes off before tax, then the rest on gross or taxable
    pay, and what the employer adds. Net pay is never below nothing."""
    gross = sum((Decimal(str(x["amount"])) for x in earnings), Decimal("0.00")).quantize(e.CENT)
    lines = [{"type": e.EARNING, "name": x["name"], "amount": str(Decimal(str(x["amount"])).quantize(e.CENT))}
             for x in earnings]
    active = sorted((r for r in rules_ if r.active), key=lambda r: (r.position, str(r.id)))
    before = Decimal("0.00")
    for r in active:
        if r.before_tax and not r.employer:
            got = one(r, gross)
            before += got
            lines.append({"type": e.DEDUCTION, "name": r.name, "amount": str(got)})
    taxable = max(gross - before, Decimal("0.00"))
    taken, employer = before, Decimal("0.00")
    for r in active:
        if r.before_tax and not r.employer:
            continue
        got = one(r, taxable if r.basis == e.TAXABLE else gross)
        if r.employer:
            employer += got
            lines.append({"type": e.EMPLOYER, "name": r.name, "amount": str(got)})
        else:
            taken += got
            lines.append({"type": e.DEDUCTION, "name": r.name, "amount": str(got)})
    return {"lines": lines, "gross": gross, "taxable": taxable, "deductions": taken, "employer": employer,
            "net": max(gross - taken, Decimal("0.00"))}


def period(start: date, end: date, pay_on: date) -> None:
    if end < start:
        raise Rejected("end_on", "period_ends_before_start")
    if (end - start).days + 1 > e.MOST_DAYS:
        raise Rejected("end_on", "period_too_long")
    if pay_on < start:
        raise Rejected("pay_on", "paid_before_period")


# Tanzania mainland, as published for 2024/25: check them before the first run.
TANZANIA = [
    {"name": "NSSF (employee)", "kind": e.PERCENT, "rate": "10", "before_tax": True},
    {"name": "PAYE", "kind": e.BANDS, "basis": e.TAXABLE, "bands": [
        {"over": "0", "rate": "0"}, {"over": "270000", "rate": "8"}, {"over": "520000", "rate": "20"},
        {"over": "760000", "rate": "25"}, {"over": "1000000", "rate": "30"}]},
    {"name": "NSSF (employer)", "kind": e.PERCENT, "rate": "10", "employer": True},
    {"name": "SDL", "kind": e.PERCENT, "rate": "3.5", "employer": True},
    {"name": "WCF", "kind": e.PERCENT, "rate": "0.5", "employer": True},
]
TEMPLATES = {"tz_mainland": TANZANIA}
