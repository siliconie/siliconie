"""Billing's rules: what a line, an invoice, a schedule and a payment may be, and how money is worked out."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from . import entities as e
from .errors import Refused, Rejected

MAX_LINES = 200
MAX_INSTALMENTS = 24
CENT = Decimal("0.01")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_PREFIX = re.compile(r"^[A-Z0-9]{1,10}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_PAYMENT_NEXT = {
    e.REPORTED: (e.RECEIVED, e.CANCELLED),
    e.INITIATED: (e.VERIFIED, e.FAILED, e.CANCELLED),
    e.RECEIVED: (e.VERIFIED, e.RECONCILED, e.CANCELLED),
    e.VERIFIED: (e.RECONCILED,),
    e.RECONCILED: (),
    e.FAILED: (),
    e.CANCELLED: (),
}


def cents(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def _number(value: Any, field: str, code: str) -> Decimal:
    try:
        found = Decimal(str(value if value not in (None, "") else "x"))
    except InvalidOperation:
        raise Rejected(field, code) from None
    if not found.is_finite():
        raise Rejected(field, code)
    return found


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if not _CURRENCY.match(found):
        raise Rejected("currency", "invalid_currency")
    return found


def amount(value: Any, field: str = "amount") -> Decimal:
    """Money: more than 0, to the cent."""
    found = _number(value, field, "invalid_amount")
    if found <= 0 or found.as_tuple().exponent < -2:
        raise Rejected(field, "invalid_amount")
    return cents(found)


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split()) if limit <= 200 else str(value or "").strip()
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def line(raw: Mapping[str, Any], i: int) -> e.Line:
    """One line of an invoice: a description, a quantity above 0, a unit price of 0 or more, and a tax rate from 0
    to 100 percent."""
    where = f"lines.{i}"
    if not isinstance(raw, Mapping):
        raise Rejected(where, "invalid")
    quantity = _number(raw.get("quantity", 1), f"{where}.quantity", "invalid_quantity")
    if quantity <= 0 or quantity.as_tuple().exponent < -3:
        raise Rejected(f"{where}.quantity", "invalid_quantity")
    price = _number(raw.get("unit_price"), f"{where}.unit_price", "invalid_amount")
    if price < 0 or price.as_tuple().exponent < -2:
        raise Rejected(f"{where}.unit_price", "invalid_amount")
    rate = _number(raw.get("tax_rate") or 0, f"{where}.tax_rate", "invalid_tax_rate")
    if not (0 <= rate <= 100) or rate.as_tuple().exponent < -2:
        raise Rejected(f"{where}.tax_rate", "invalid_tax_rate")
    return e.Line(description=text(raw.get("description"), f"{where}.description", 300, required=True),
                  quantity=quantity, unit_price=cents(price), tax_rate=rate,
                  unit=text(raw.get("unit"), f"{where}.unit", 20))


def lines(raw: Any) -> list[e.Line]:
    if not isinstance(raw, list):
        raise Rejected("lines", "invalid")
    if len(raw) > MAX_LINES:
        raise Rejected("lines", "too_many")
    return [line(x, i) for i, x in enumerate(raw)]


def subtotal(x: e.Line) -> Decimal:
    return cents(x.quantity * x.unit_price)


def tax(x: e.Line) -> Decimal:
    return cents(subtotal(x) * x.tax_rate / 100)


def stored(x: e.Line) -> dict[str, Any]:
    """A line as the invoice keeps it, with what it comes to."""
    return {"description": x.description, "quantity": str(x.quantity.normalize()), "unit": x.unit,
            "unit_price": str(x.unit_price), "tax_rate": str(x.tax_rate.normalize()),
            "subtotal": str(subtotal(x)), "tax": str(tax(x)), "total": str(subtotal(x) + tax(x))}


def discount(value: Any, most: Decimal) -> Decimal:
    """What is taken off an invoice: cents, from nothing up to its subtotal and tax."""
    amount = _number(value or 0, "discount", "invalid_amount")
    if amount < 0 or amount.as_tuple().exponent < -2 or amount > most:
        raise Rejected("discount", "invalid_amount")
    return cents(amount)


def totals(found: list[e.Line]) -> tuple[Decimal, Decimal, Decimal]:
    """(subtotal, tax, total)."""
    sub = sum((subtotal(x) for x in found), e.ZERO)
    taxes = sum((tax(x) for x in found), e.ZERO)
    return sub, taxes, sub + taxes


def customer(name: Any, email: Any, phone: Any) -> tuple[str, str, str]:
    found = (text(name, "customer_name", 160), text(email, "customer_email", 200).lower(),
             text(phone, "customer_phone", 32))
    if found[1] and not _EMAIL.match(found[1]):
        raise Rejected("customer_email", "invalid_email")
    return found


def dates(issue: date | None, due: date | None) -> None:
    if issue and due and due < issue:
        raise Rejected("due_date", "due_before_issue")


def _day(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Rejected(field, "invalid_date") from None


def schedule(total: Decimal, parts: Sequence[Mapping[str, Any]], default_due: date) -> list[tuple[str, date, Decimal]]:
    """[(label, due_date, amount)]. Each part gives an ``amount`` or a ``percent``; the last part may give neither,
    and always takes what rounding left, so the instalments add up to ``total`` exactly. No parts: one instalment
    for the whole."""
    if not parts:
        return [("Full payment", default_due, total)]
    if not isinstance(parts, list):
        raise Rejected("schedule", "invalid")
    if len(parts) > MAX_INSTALMENTS:
        raise Rejected("schedule", "too_many")
    out: list[tuple[str, date, Decimal]] = []
    running, last_due = e.ZERO, None
    for i, p in enumerate(parts):
        where = f"schedule.{i}"
        if not isinstance(p, Mapping):
            raise Rejected(where, "invalid")
        due = _day(p["due_date"], f"{where}.due_date") if p.get("due_date") else default_due
        if last_due is not None and due < last_due:
            raise Rejected(f"{where}.due_date", "instalments_out_of_order")
        last_due = due
        label = text(p.get("label") or f"Instalment {i + 1}", f"{where}.label", 80)
        last = i == len(parts) - 1
        if p.get("amount") not in (None, ""):
            value = amount(p["amount"], f"{where}.amount")
        elif p.get("percent") not in (None, ""):
            pct = _number(p["percent"], f"{where}.percent", "invalid_percent")
            if not (0 < pct <= 100):
                raise Rejected(f"{where}.percent", "invalid_percent")
            value = cents(total * pct / 100)
            if last:
                rest = total - running
                if abs(rest - value) > CENT * len(parts):
                    raise Rejected("schedule", "percents_not_100")
                value = rest  # take what rounding left
        elif last:
            value = total - running
        else:
            raise Rejected(f"{where}.amount", "required")
        if value <= 0:
            raise Rejected(f"{where}.amount", "invalid_amount")
        running += value
        out.append((label, due, value))
    if running != total:
        raise Rejected("schedule", "schedule_not_total")
    return out


def allocate(instalments: Sequence[e.Instalment], payments: Sequence[e.Payment]) -> dict[Any, Decimal]:
    """What each instalment has been paid, from every counted payment: one aimed at an instalment fills it first
    (what is over moves on), the rest fill instalments in the order they are due."""
    order = sorted(instalments, key=lambda x: (x.due_date, x.seq))
    paid = {i.id: e.ZERO for i in order}
    cap = {i.id: (e.ZERO if i.status == e.WAIVED else i.amount) for i in order}
    pool = e.ZERO

    def when(p: e.Payment) -> float:
        moment = p.received_at or p.created_at
        return moment.timestamp() if moment else 0.0

    for p in sorted((p for p in payments if p.counted), key=when):
        left = p.amount
        if p.instalment_id in paid:
            take = min(left, cap[p.instalment_id] - paid[p.instalment_id])
            paid[p.instalment_id] += take
            left -= take
        pool += left
    for i in order:
        take = min(pool, cap[i.id] - paid[i.id])
        paid[i.id] += take
        pool -= take
    return paid


def instalment_status(i: e.Instalment) -> str:
    if i.status == e.WAIVED:
        return e.WAIVED
    if i.paid >= i.amount:
        return e.PAID
    return e.PARTLY_PAID if i.paid > 0 else e.PENDING


def invoice_status(inv: e.Invoice) -> str:
    """An open invoice's status from what it has been paid."""
    if inv.status in (e.DRAFT, e.VOID):
        return inv.status
    if inv.amount_paid + inv.waived >= inv.total:
        return e.PAID
    return e.PARTLY_PAID if inv.amount_paid > 0 else e.ISSUED


def may_move(payment: e.Payment, status: str) -> None:
    if status not in _PAYMENT_NEXT.get(payment.status, ()):
        raise Refused("payment_cannot_move")


def method(value: Any) -> str:
    found = str(value or "").strip()
    if found not in e.METHODS:
        raise Rejected("method", "invalid_payment_method")
    return found


def prefix(value: Any) -> str:
    found = str(value or "INV").strip().upper()
    return found if _PREFIX.match(found) else "INV"


def number(prefix_: str, year: int, n: int) -> str:
    return f"{prefix(prefix_)}-{year}-{n:04d}"


def payable(inv: e.Invoice, value: Decimal | None) -> Decimal:
    """What a payment pays: the balance, or a part of it."""
    if not inv.is_open:
        raise Refused("invoice_not_open")
    if value is None:
        return inv.balance
    if value > inv.balance:
        raise Rejected("amount", "more_than_balance")
    return value
