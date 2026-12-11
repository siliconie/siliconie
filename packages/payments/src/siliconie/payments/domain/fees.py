"""Fees: what the platform takes for moving a place's money, while it holds that money.

A fee rule says what one kind of movement costs: a percentage of the amount plus a flat amount, kept between an
optional least and most. A rule names which way the money goes (``collect`` or ``payout``) and may narrow itself
to a provider, a method, a currency and a place; an empty one covers any. The most specific rule that matches
wins: a place's own rule first, then a provider's, a method's, a currency's. With no rule, moving money is free.

A collection's fee comes out of what the place is credited; a payout's comes out of what it asked to send, so
what arrives is the amount less the fee.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from .entities import METHODS
from .errors import Rejected

COLLECT, PAYOUT = "collect", "payout"
DIRECTIONS = (COLLECT, PAYOUT)
ZERO, CENT, HUNDRED = Decimal("0"), Decimal("0.01"), Decimal("100")


@dataclass
class FeeRule:
    id: UUID
    direction: str
    provider: str = ""
    method: str = ""
    currency: str = ""
    container_id: UUID | None = None  # a place's own rule; None for everyone
    percent: Decimal = ZERO  # 1.50 is 1.5%
    flat: Decimal = ZERO
    least: Decimal | None = None
    most: Decimal | None = None
    updated_by: UUID | None = None
    updated_at: datetime | None = None

    def matches(self, direction: str, provider: str, method: str, currency: str, place: UUID | None) -> bool:
        return (self.direction == direction and self.provider in ("", provider) and self.method in ("", method)
                and self.currency in ("", currency) and self.container_id in (None, place))

    @property
    def specificity(self) -> tuple[bool, bool, bool, bool]:
        return (self.container_id is not None, bool(self.provider), bool(self.method), bool(self.currency))


def closest(rules: list[FeeRule], direction: str, provider: str, method: str, currency: str,
            place: UUID | None) -> FeeRule | None:
    found = [r for r in rules if r.matches(direction, provider, method, currency, place)]
    return max(found, key=lambda r: r.specificity) if found else None


def fee(rule: FeeRule | None, amount: Decimal) -> Decimal:
    """What a rule takes from an amount: never below zero, never more than the amount."""
    if rule is None:
        return ZERO
    total = (amount * rule.percent / HUNDRED + rule.flat).quantize(CENT, rounding=ROUND_HALF_UP)
    if rule.least is not None:
        total = max(total, rule.least)
    if rule.most is not None:
        total = min(total, rule.most)
    return min(max(total, ZERO), amount)


def _decimal(field: str, value: Any, *, most: Decimal | None = None) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_fee") from None
    if not number.is_finite() or number < ZERO or (most is not None and number > most) \
            or number != number.quantize(CENT):
        raise Rejected(field, "invalid_fee")
    return number.quantize(CENT)


def clean(rule: FeeRule, percent: Any, flat: Any, least: Any, most: Any) -> FeeRule:
    """A rule's direction, method and amounts, checked. Amounts are decimals with at most two places."""
    if rule.direction not in DIRECTIONS:
        raise Rejected("direction", "invalid_direction")
    if rule.method and rule.method not in METHODS:
        raise Rejected("method", "invalid_method")
    rule.percent = _decimal("percent", percent or 0, most=HUNDRED)
    rule.flat = _decimal("flat", flat or 0, most=Decimal("9999999999999.99"))
    rule.least = None if least in (None, "") else _decimal("least", least)
    rule.most = None if most in (None, "") else _decimal("most", most)
    if rule.least is not None and rule.most is not None and rule.least > rule.most:
        raise Rejected("most", "fee_range_reversed")
    return rule
