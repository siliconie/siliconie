"""The rules plans, parameters, periods and usage follow."""
from __future__ import annotations

import calendar
import re
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from . import entities as e
from .errors import Rejected

_CODE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_KIND = re.compile(r"^[a-z0-9_.-]{0,40}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_GIFT_CODE = re.compile(r"^[A-Z0-9-]{4,40}$")
MAX_ITEMS = 20  # features, benefits
MAX_PARAMETERS = 30
MAX_GRANT_DAYS = 365
MAX_TRIAL_DAYS = 365


def text(value: Any, field: str, *, most: int, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def note(value: Any, field: str, most: int = 2000) -> str:
    """Longer text that keeps its lines."""
    found = str(value or "").strip()
    if len(found) > most:
        raise Rejected(field, "too_long")
    return found


def code(value: Any, field: str = "code") -> str:
    found = str(value or "").strip().lower()
    if not _CODE.match(found):
        raise Rejected(field, "invalid_code")
    return found


def kind(value: Any) -> str:
    found = str(value or "").strip().lower()
    if not _KIND.match(found):
        raise Rejected("kind", "invalid_kind")
    return found


def currency(value: Any) -> str:
    found = str(value or "").strip().upper()
    if not _CURRENCY.match(found):
        raise Rejected("currency", "invalid_currency")
    return found


def _decimal(value: Any, field: str, code: str) -> Decimal:
    try:
        found = Decimal(str(value if value not in (None, "") else "x"))
    except InvalidOperation:
        raise Rejected(field, code) from None
    if not found.is_finite() or found < 0 or found.as_tuple().exponent < -2:
        raise Rejected(field, code)
    return found.quantize(Decimal("0.01"))


def price(value: Any, field: str = "price") -> Decimal:
    """A plan's price: 0 or more, to the cent."""
    return _decimal(value, field, "invalid_price")


def amount(value: Any, field: str = "amount") -> Decimal:
    """Money to pay: more than 0."""
    found = _decimal(value, field, "invalid_amount")
    if found <= 0:
        raise Rejected(field, "invalid_amount")
    return found


def whole(value: Any, field: str, *, least: int, most: int) -> int:
    if isinstance(value, bool):
        raise Rejected(field, "invalid_number")
    try:
        found = int(value)
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_number") from None
    if found != value and str(found) != str(value).strip():
        raise Rejected(field, "invalid_number")
    if not least <= found <= most:
        raise Rejected(field, "out_of_range")
    return found


def items(values: Any, field: str) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple)):
        raise Rejected(field, "invalid_list")
    found = [text(v, field, most=200) for v in values]
    found = [v for v in found if v]
    if len(found) > MAX_ITEMS:
        raise Rejected(field, "too_many")
    return found


def labels(values: Any) -> list[str]:
    found = list(dict.fromkeys(items(values, "labels")))
    if any(v not in e.LABELS for v in found):
        raise Rejected("labels", "unknown_label")
    if len(found) > e.MAX_LABELS:
        raise Rejected("labels", "too_many")
    return found


def choice(value: Any, field: str, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise Rejected(field, f"invalid_{field}")
    return value


def gift_code(value: Any) -> str:
    found = str(value or "").strip().upper()
    if not _GIFT_CODE.match(found):
        raise Rejected("code", "invalid_gift_code")
    return found


# -- periods ------------------------------------------------------------------

def _add_months(at: datetime, months: int) -> datetime:
    """The same day ``months`` later; the month's last day when it has fewer days."""
    index = at.month - 1 + months
    year, month = at.year + index // 12, index % 12 + 1
    return at.replace(year=year, month=month, day=min(at.day, calendar.monthrange(year, month)[1]))


def period_after(plan: e.Plan, start: datetime) -> datetime:
    """When a period of the plan that starts at ``start`` ends, by the calendar: a month from 31 January ends on
    the last day of February."""
    if plan.interval == "day":
        return start + timedelta(days=plan.every)
    if plan.interval == "week":
        return start + timedelta(weeks=plan.every)
    if plan.interval == "year":
        return _add_months(start, 12 * plan.every)
    return _add_months(start, plan.every)


def retry_after(plan: e.Plan, days: int) -> timedelta:
    """How long to wait before trying a failed charge again: ``days``, but for a plan counted in days never longer
    than its period, so that a one-day plan is not kept open for days unpaid."""
    return timedelta(days=min(days, plan.every) if plan.interval == "day" else days)


def monthly(plan: e.Plan) -> Decimal:
    """What the plan brings in a month, for recurring income figures."""
    if plan.interval == "day":
        per_month = plan.price * Decimal(365) / Decimal(12 * plan.every)
    elif plan.interval == "week":
        per_month = plan.price * Decimal(52) / Decimal(12 * plan.every)
    elif plan.interval == "year":
        per_month = plan.price / Decimal(12 * plan.every)
    else:
        per_month = plan.price / Decimal(plan.every)
    return per_month.quantize(Decimal("0.01"))


# -- parameters ---------------------------------------------------------------

def parameter(p: e.Parameter) -> e.Parameter:
    """Check a parameter, and answer it tidied."""
    key = str(p.key or "").strip()
    if not _KEY.match(key):
        raise Rejected("key", "invalid_key")
    name = text(p.name, "name", most=100, required=True)
    value_type = choice(p.value_type, "value_type", e.VALUE_TYPES)
    enforcement = choice(p.enforcement, "enforcement", e.ENFORCEMENTS)
    reset = choice(p.reset, "reset", e.RESETS)
    limit = p.limit
    if value_type == "number":
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 0):
            raise Rejected("limit", "invalid_limit")
    elif value_type == "boolean":
        if not isinstance(limit, bool):
            raise Rejected("limit", "invalid_limit")
    elif not isinstance(limit, str) or len(limit) > 200:
        raise Rejected("limit", "invalid_limit")
    if reset != "never" and value_type != "number":
        raise Rejected("reset", "only_numbers_reset")
    return replace(p, key=key, name=name, value_type=value_type, enforcement=enforcement, reset=reset,
                   unit=text(p.unit, "unit", most=30), description=text(p.description, "description", most=300))


def snapshot(p: e.Parameter, usage_id, subscription_id, period_start: datetime | None) -> e.Usage:
    return e.Usage(id=usage_id, subscription_id=subscription_id, key=p.key, name=p.name, value_type=p.value_type,
                   limit=p.limit, unit=p.unit, enforcement=p.enforcement, reset=p.reset, used=0,
                   period_start=period_start)


def in_period(u: e.Usage, period_start: datetime | None) -> e.Usage:
    """A counter that resets each period starts again at 0 when its subscription is in a new period."""
    if u.reset == "period" and period_start is not None and u.period_start != period_start:
        return replace(u, used=0, period_start=period_start)
    return u


def evaluate(u: e.Usage, amount: int) -> e.Decision:
    limit = u.limit if isinstance(u.limit, int) and not isinstance(u.limit, bool) else None
    after = u.used + amount
    exceeded = limit is not None and after > limit
    allowed = not exceeded or u.enforcement == "soft"
    remaining = None if limit is None else max(limit - after, 0)
    return e.Decision(key=u.key, allowed=allowed, exceeded=exceeded, enforcement=u.enforcement, amount=amount,
                      used_before=u.used, used_after=after, limit=limit, remaining=remaining)
