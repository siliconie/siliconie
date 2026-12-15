"""Schedules' rules: timetables, the runs they make in a range of days, and capacity."""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import entities as e
from .errors import Rejected

_SERVICE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
_TIME = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
LONGEST_RANGE = 62


def text(value: Any, field: str, limit: int, *, required: bool = False) -> str:
    found = " ".join(str(value or "").split())
    if required and not found:
        raise Rejected(field, "required")
    if len(found) > limit:
        raise Rejected(field, "too_long")
    return found


def service(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 80 or not _SERVICE.match(value):
        raise Rejected("service", "invalid_schedule_service")
    return value


def weekdays(values: Any) -> list[int]:
    if not isinstance(values, list) or not values or any(isinstance(v, bool) or v not in range(7) for v in values):
        raise Rejected("weekdays", "invalid_weekdays")
    return sorted(set(values))


def times(values: Any) -> list[str]:
    if not isinstance(values, list) or not values or len(values) > 48 or \
            any(not isinstance(v, str) or not _TIME.match(v) for v in values):
        raise Rejected("times", "invalid_times")
    return sorted(set(values))


def zone(value: Any) -> str:
    try:
        ZoneInfo(str(value))
    except (ZoneInfoNotFoundError, ValueError):
        raise Rejected("time_zone", "invalid_time_zone") from None
    return str(value)


def minutes(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 60 * 24 * 60:
        raise Rejected("minutes", "invalid")
    return value


def amounts(value: Any, field: str = "capacity") -> dict[str, Decimal]:
    """``{"kg": 800, "m3": "12.5", "seats": 40}``: any of the measures, each zero or more."""
    if value in (None, ""):
        return {}
    if not isinstance(value, dict) or any(k not in e.MEASURES for k in value):
        raise Rejected(field, "invalid_capacity")
    found = {}
    for k, v in value.items():
        if v in (None, ""):
            continue
        if isinstance(v, bool):
            raise Rejected(field, "invalid_capacity")
        try:
            n = Decimal(str(v))
        except (InvalidOperation, ValueError):
            raise Rejected(field, "invalid_capacity") from None
        if not n.is_finite() or n < 0 or n > Decimal("1000000000"):
            raise Rejected(field, "invalid_capacity")
        n = n.quantize(Decimal("0.001"))
        found[k] = n.quantize(Decimal(1)) if n == n.to_integral_value() else n.normalize()
    return found


def runs(t: e.Timetable, start: date, end: date) -> list[tuple[datetime, datetime]]:
    """When the timetable's runs leave and arrive, for the days from ``start`` to ``end``, in UTC."""
    if (end - start).days > LONGEST_RANGE:
        raise Rejected("end", "range_too_long")
    here = ZoneInfo(t.time_zone)
    found = []
    day = max(start, t.starts_on) if t.starts_on else start
    last = min(end, t.ends_on) if t.ends_on else end
    while day <= last:
        if day.weekday() in t.weekdays:
            for hhmm in t.times:
                h, m = map(int, hhmm.split(":"))
                leaves = datetime.combine(day, time(h, m), tzinfo=here).astimezone(ZoneInfo("UTC"))
                found.append((leaves, leaves + timedelta(minutes=t.minutes)))
        day += timedelta(days=1)
    return found


def room(d: e.Departure) -> dict[str, Decimal]:
    """What the departure can still carry, for the measures it limits."""
    return {k: cap - d.held.get(k, Decimal("0")) for k, cap in d.capacity.items()}


def fits(d: e.Departure, wanted: dict[str, Decimal]) -> bool:
    left = room(d)
    return all(k not in left or v <= left[k] for k, v in wanted.items())


def add(a: dict[str, Decimal], b: dict[str, Decimal], sign: int = 1) -> dict[str, Decimal]:
    found = dict(a)
    for k, v in b.items():
        found[k] = max(found.get(k, Decimal("0")) + sign * v, Decimal("0"))
    return {k: v for k, v in found.items() if v}
