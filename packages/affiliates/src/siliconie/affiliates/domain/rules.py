"""Affiliates' rules, free of storage."""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Refused, Rejected

CODE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,23}$")
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
CENT = Decimal("0.01")


def percent(value: Any, field: str = "percent") -> Decimal:
    try:
        found = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise Rejected(field, "invalid_commission_rate") from None
    if not found.is_finite() or not Decimal("0") < found <= Decimal("90"):
        raise Rejected(field, "invalid_commission_rate")
    return found.quantize(CENT, rounding=ROUND_HALF_UP)


def days(value: Any, field: str, least: int, most: int) -> int:
    try:
        found = int(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_program_days") from None
    if not least <= found <= most:
        raise Rejected(field, "invalid_program_days")
    return found


def code(value: str) -> str:
    found = (value or "").strip().upper()
    if not CODE.match(found):
        raise Rejected("code", "invalid_affiliate_code")
    return found


def new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(8))


def rate(program: e.Program, affiliate: e.Affiliate) -> Decimal:
    return affiliate.percent if affiliate.percent is not None else program.percent


def earned(base: Decimal, pct: Decimal) -> Decimal:
    return (max(base, e.ZERO) * pct / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)


def counts(referral: e.Referral | None, placed_at: datetime | None, now: datetime) -> bool:
    """A referral earns for an order placed while it was on, paid before it expired."""
    if referral is None:
        return False
    if placed_at is not None and placed_at < referral.at:
        return False  # the code came after the order: no buying a commission for an order already placed
    return now <= referral.expires_at


def referral_until(program: e.Program, at: datetime) -> datetime:
    return at + timedelta(days=program.window_days)


def earns_until(program: e.Program, at: datetime) -> datetime:
    """How long a place referred to a fee program earns its affiliate."""
    return at + timedelta(days=program.earn_days)


def owed_now(order_total: Decimal, refunded: Decimal, cancelled: bool, first: Decimal) -> Decimal:
    """What the order's commissions should come to now: nothing once it is called off, else the share of the first
    commission that refunds left."""
    if cancelled or order_total <= 0:
        return e.ZERO
    kept = max(e.ZERO, order_total - refunded) / order_total
    return (first * kept).quantize(CENT, rounding=ROUND_HALF_UP)


def may_join(program: e.Program | None) -> None:
    if program is None or not program.active:
        raise Refused("no_affiliate_program")


def decide(affiliate: e.Affiliate, status: str) -> None:
    if status not in (e.APPROVED, e.SUSPENDED):
        raise Rejected("status", "invalid_affiliate_status")
    if affiliate.status == e.LEFT:
        raise Refused("affiliate_left")
    affiliate.status = status
