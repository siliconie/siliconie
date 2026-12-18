"""Promotions' rules: what a promotion may say, whether it is on, and how a basket is priced with them.

Pricing, in order: each line takes the best sale on it (a lower unit price); bundles then price units together
(the dearest units first, so the buyer saves most); a code then takes its part off what it covers; and delivery is
free when a free-delivery promotion's covered lines reach its minimum. Amounts are in cents, never below zero."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

CENT = Decimal("0.01")
CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,23}$")
MAX_TARGETS = 200


def cents(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def text(value: Any, field_name: str, most: int, *, required: bool = False) -> str:
    found = "" if value is None else str(value).strip()
    if required and not found:
        raise Rejected(field_name, "required")
    if len(found) > most:
        raise Rejected(field_name, "too_long")
    return found


def number(value: Any, field_name: str) -> Decimal:
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise Rejected(field_name, "invalid_amount") from None
    if not found.is_finite():
        raise Rejected(field_name, "invalid_amount")
    return found


def money(value: Any, field_name: str, *, positive: bool = False) -> Decimal:
    found = number(value or 0, field_name)
    if found < 0 or (positive and found <= 0) or found.as_tuple().exponent < -2:
        raise Rejected(field_name, "invalid_amount")
    return cents(found)


def count(value: Any, field_name: str, least: int, most: int) -> int | None:
    if value in (None, ""):
        return None
    try:
        found = int(value)
    except (TypeError, ValueError):
        raise Rejected(field_name, "invalid") from None
    if not least <= found <= most:
        raise Rejected(field_name, "invalid")
    return found


def code(value: Any) -> str:
    found = text(value, "code", 24, required=True).upper()
    if not CODE_RE.match(found):
        raise Rejected("code", "invalid_promotion_code")
    return found


def currency(value: Any) -> str:
    found = text(value, "currency", 3).upper()
    if found and not re.fullmatch(r"[A-Z]{3}", found):
        raise Rejected("currency", "invalid")
    return found


def targets(scope: str, values: Any) -> list[str]:
    if scope == e.ALL:
        return []
    if not isinstance(values, list) or not values:
        raise Rejected("targets", "required")
    if len(values) > MAX_TARGETS:
        raise Rejected("targets", "too_many")
    out: list[str] = []
    for v in values:
        try:
            found = str(UUID(str(v)))
        except ValueError:
            raise Rejected("targets", "invalid") from None
        if found not in out:
            out.append(found)
    return out


def check(p: e.Promotion) -> None:
    """Whether a promotion, as changed, says something whole."""
    if p.kind not in e.KINDS:
        raise Rejected("kind", "invalid")
    if p.benefit not in e.BENEFITS:
        raise Rejected("benefit", "invalid")
    if p.scope not in e.SCOPES:
        raise Rejected("scope", "invalid")
    if p.kind == e.CODE and not p.code:
        raise Rejected("code", "required")
    if p.benefit == e.PERCENT and not (0 < p.value <= 100):
        raise Rejected("value", "invalid_percent")
    if p.benefit == e.AMOUNT and p.value <= 0:
        raise Rejected("value", "invalid_amount")
    if p.benefit == e.BUNDLE and (p.bundle_quantity < 2 or p.bundle_price <= 0):
        raise Rejected("bundle_quantity" if p.bundle_quantity < 2 else "bundle_price", "invalid")
    needs_currency = p.benefit in (e.AMOUNT, e.BUNDLE) or p.min_subtotal > 0
    if needs_currency and not p.currency:
        raise Rejected("currency", "required")
    if p.starts_at and p.ends_at and p.ends_at <= p.starts_at:
        raise Rejected("ends_at", "promotion_ends_before_start")


def status(p: e.Promotion, at: datetime) -> str:
    """``scheduled`` (not started), ``live``, ``used_up`` or ``ended``."""
    if not p.active or (p.ends_at is not None and at >= p.ends_at):
        return "ended"
    if p.starts_at is not None and at < p.starts_at:
        return "scheduled"
    if p.max_uses is not None and p.uses >= p.max_uses:
        return "used_up"
    return "live"


def _amount(cur: str, value: Decimal) -> str:
    shown = f"{value:,.0f}" if value == value.to_integral() else f"{value:,.2f}"
    return f"{cur} {shown}"


def label(p: e.Promotion) -> str:
    """How buyers are told of it: its name, or what it gives."""
    if p.name:
        return p.name
    if p.benefit == e.PERCENT:
        return f"{format(p.value.normalize(), 'f')}% off"
    if p.benefit == e.AMOUNT:
        return f"{_amount(p.currency, p.value)} off"
    if p.benefit == e.BUNDLE:
        return f"{p.bundle_quantity} for {_amount(p.currency, p.bundle_price)}"
    if p.min_subtotal > 0:
        return f"Free delivery over {_amount(p.currency, p.min_subtotal)}"
    return "Free delivery"


# Pricing a basket.

@dataclass
class Line:
    key: str
    item: str
    categories: list[str]
    quantity: Decimal
    unit_price: Decimal


@dataclass
class Priced:
    unit_price: dict[str, Decimal] = field(default_factory=dict)  # by line, when a sale lowered it
    sale_label: dict[str, str] = field(default_factory=dict)
    discount: dict[str, Decimal] = field(default_factory=dict)  # by line: what bundles and the code take off it
    notes: list[str] = field(default_factory=list)  # what was taken off the whole, for the invoice
    free_delivery: bool = False
    applied: dict[UUID, Decimal] = field(default_factory=dict)  # promotions used, with what each took off
    deals: dict[str, list[str]] = field(default_factory=dict)  # by line: other offers it is part of

    def total_discount(self) -> Decimal:
        return sum(self.discount.values(), e.ZERO)


def covers(p: e.Promotion, line: Line) -> bool:
    if p.scope == e.ALL:
        return True
    if p.scope == e.ITEMS:
        return line.item in p.targets
    return any(c in p.targets for c in line.categories)


def _fits(p: e.Promotion, at: datetime, basket_currency: str) -> bool:
    return status(p, at) == "live" and (not p.currency or p.currency == basket_currency)


def _price_of(priced: Priced, line: Line) -> Decimal:
    return priced.unit_price.get(line.key, line.unit_price)


def _net(priced: Priced, line: Line) -> Decimal:
    return cents(_price_of(priced, line) * line.quantity) - priced.discount.get(line.key, e.ZERO)


def _share(priced: Priced, lines: list[Line], amount: Decimal) -> None:
    """Spread an amount over lines by what they cost, the last taking what rounding leaves."""
    worth = [(x, _net(priced, x)) for x in lines]
    whole = sum((w for _, w in worth), e.ZERO)
    if whole <= 0 or amount <= 0:
        return
    left = amount
    for i, (x, w) in enumerate(worth):
        part = left if i == len(worth) - 1 else min(left, cents(amount * w / whole))
        priced.discount[x.key] = priced.discount.get(x.key, e.ZERO) + part
        left -= part


def _bundle(p: e.Promotion, priced: Priced, lines: list[Line]) -> tuple[Decimal, dict[str, Decimal]]:
    """What a bundle saves on these lines, and by line: whole units only, dearest first."""
    units: list[tuple[Decimal, str]] = []
    for x in lines:
        whole = int(x.quantity) if x.quantity == x.quantity.to_integral() else 0
        units += [(_price_of(priced, x), x.key)] * whole
    units.sort(key=lambda u: u[0], reverse=True)
    saved, by_line = e.ZERO, {}
    n = p.bundle_quantity
    for start in range(0, len(units) - len(units) % n, n):
        group = units[start:start + n]
        worth = sum((u[0] for u in group), e.ZERO)
        off = worth - p.bundle_price
        if off <= 0:
            continue
        saved += off
        left = off
        for i, (each, key) in enumerate(group):
            part = left if i == n - 1 else min(left, cents(off * each / worth))
            by_line[key] = by_line.get(key, e.ZERO) + part
            left -= part
    return saved, by_line


def price(promotions: list[e.Promotion], lines: list[Line], basket_currency: str, at: datetime, *,
          code: str = "", used: dict[UUID, int] | None = None) -> Priced:
    """Price a basket of one place. ``used`` counts the buyer's own held uses of each promotion (None: no buyer
    yet). A ``code`` that is unknown, not on, or used up is refused."""
    used = used or {}
    priced = Priced()

    def allowed(p: e.Promotion) -> bool:
        return p.max_per_person is None or used.get(p.id, 0) < p.max_per_person

    given = None
    if code:
        wanted = code.strip().upper()
        given = next((p for p in promotions if p.kind == e.CODE and p.code == wanted), None)
        if given is None:
            raise Refused("promotion_code_unknown")
        state = status(given, at)
        if state != "live":
            raise Refused({"scheduled": "promotion_code_not_started", "used_up": "promotion_code_used_up"}.get(
                state, "promotion_code_ended"))
        if given.currency and given.currency != basket_currency:
            raise Refused("promotion_code_not_here")
        if not allowed(given):
            raise Refused("promotion_code_used")
    sales = [p for p in promotions if p.kind == e.SALE and _fits(p, at, basket_currency) and allowed(p)]

    # Sales: each line takes the lowest price any sale on it gives.
    for x in lines:
        best, why = x.unit_price, None
        for p in sales:
            if p.benefit not in (e.PERCENT, e.AMOUNT) or not covers(p, x):
                continue
            off = cents(x.unit_price * p.value / 100) if p.benefit == e.PERCENT else p.value
            if x.unit_price - off < best:
                best, why = max(e.ZERO, x.unit_price - off), p
        if why is not None:
            priced.unit_price[x.key], priced.sale_label[x.key] = best, label(why)
            saved = cents((x.unit_price - best) * x.quantity)
            priced.applied[why.id] = priced.applied.get(why.id, e.ZERO) + saved

    # Bundles: each line in at most one, the one that saves most first.
    bundles = [p for p in sales if p.benefit == e.BUNDLE]
    if given is not None and given.benefit == e.BUNDLE:
        bundles.append(given)
    taken: set[str] = set()
    while True:
        best_off, best_p, best_lines = e.ZERO, None, {}
        for p in bundles:
            if p.id in priced.applied:
                continue
            open_lines = [x for x in lines if x.key not in taken and covers(p, x)]
            off, by_line = _bundle(p, priced, open_lines)
            if off > best_off:
                best_off, best_p, best_lines = off, p, by_line
        if best_p is None:
            break
        for key, part in best_lines.items():
            priced.discount[key] = priced.discount.get(key, e.ZERO) + part
            taken.add(key)
        priced.applied[best_p.id] = best_off
        priced.notes.append(label(best_p))

    # The code: its part off what it covers, once what it covers reaches its minimum.
    if given is not None and given.benefit in (e.PERCENT, e.AMOUNT, e.FREE_DELIVERY):
        covered = [x for x in lines if covers(given, x)]
        worth = sum((_net(priced, x) for x in covered), e.ZERO)
        if not covered:
            raise Refused("promotion_code_not_for_these")
        if worth < given.min_subtotal:
            raise Refused("promotion_code_minimum")
        if given.benefit == e.FREE_DELIVERY:
            priced.free_delivery = True
            priced.applied[given.id] = e.ZERO
        else:
            off = cents(worth * given.value / 100) if given.benefit == e.PERCENT else min(given.value, worth)
            _share(priced, covered, off)
            priced.applied[given.id] = off
        priced.notes.append(f"Code {given.code}" if not given.name else f"{given.name} ({given.code})")
    elif given is not None and given.id not in priced.applied:
        raise Refused("promotion_code_not_for_these")

    # Free delivery by itself, once what it covers comes to its minimum.
    if not priced.free_delivery:
        for p in sales:
            if p.benefit != e.FREE_DELIVERY:
                continue
            covered = [x for x in lines if covers(p, x)]
            if covered and sum((_net(priced, x) for x in covered), e.ZERO) >= p.min_subtotal:
                priced.free_delivery = True
                priced.applied[p.id] = e.ZERO
                break

    # What else each line is part of, to tell the buyer.
    for x in lines:
        others = [label(p) for p in sales if p.benefit in (e.BUNDLE, e.FREE_DELIVERY) and covers(p, x)]
        if others:
            priced.deals[x.key] = others
    return priced
