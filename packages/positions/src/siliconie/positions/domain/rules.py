"""Positions' rules, apart from any storage."""
from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from . import entities as e
from .errors import Refused, Rejected

MOST_ROLES = 10
_CODE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if needed and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def long_text(value: Any, field: str, most: int = 10000) -> str:
    found = str(value or "").strip()
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def pay(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        found = Decimal(str(value))
    except InvalidOperation:
        raise Rejected(field, "invalid_pay") from None
    if not found.is_finite() or found < 0 or found >= Decimal("1e13") or found != found.quantize(Decimal("0.01")):
        raise Rejected(field, "invalid_pay")
    return found.quantize(Decimal("0.01"))


def pay_range(job: e.Job) -> None:
    if job.pay_min is not None and job.pay_max is not None and job.pay_min > job.pay_max:
        raise Rejected("pay_max", "pay_range_upside_down")
    if (job.pay_min is not None or job.pay_max is not None) and not job.currency:
        raise Rejected("currency", "required")


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if found and not _CURRENCY.match(found):
        raise Rejected("currency", "invalid_currency")
    return found


def headcount(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 10000:
        raise Rejected("headcount", "out_of_range")
    return value


def roles(values: Any) -> list[str]:
    out = []
    for raw in values or []:
        code = str(raw or "").strip()
        if not _CODE.match(code):
            raise Rejected("roles", "invalid_role_code")
        if code not in out:
            out.append(code)
    if len(out) > MOST_ROLES:
        raise Rejected("roles", "too_many")
    return out


def status(value: Any) -> str:
    if value not in e.STATUSES:
        raise Rejected("status", "invalid_position_status")
    return value


def readiness(value: Any) -> str:
    if value not in e.READINESS:
        raise Rejected("readiness", "invalid_readiness")
    return value


def no_loop(position: UUID, reports_to: UUID | None, boss_of: Callable[[UUID], UUID | None]) -> None:
    """A position never reports, at any distance, to itself."""
    seen, at = {position}, reports_to
    while at is not None:
        if at in seen:
            raise Refused("reporting_loop")
        seen.add(at)
        at = boss_of(at)
