"""Bookings' rules: checking values, opening hours, and the open slots."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .errors import Rejected


def text(value: Any, name: str, limit: int, *, needed: bool = False) -> str:
    out = " ".join(str(value or "").split())
    if needed and not out:
        raise Rejected(name, "required")
    if len(out) > limit:
        raise Rejected(name, "too_long")
    return out


def number(value: Any, name: str, low: int, high: int) -> int:
    try:
        out = int(value)
    except (TypeError, ValueError):
        raise Rejected(name, "invalid") from None
    if out < low or out > high:
        raise Rejected(name, "out_of_range")
    return out


def money(value: Any, name: str) -> Decimal:
    try:
        out = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise Rejected(name, "invalid") from None
    if out < 0 or out > Decimal("100000000"):
        raise Rejected(name, "out_of_range")
    return out


def zone(value: Any) -> str:
    name = str(value or "").strip()
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise Rejected("time_zone", "invalid_time_zone") from None
    return name


def _clock(value: Any) -> time:
    try:
        h, m = str(value).split(":")
        return time(int(h), int(m))
    except (ValueError, TypeError):
        raise Rejected("hours", "invalid_booking_hours") from None


def hours(value: Any) -> list[dict[str, Any]]:
    """Weekly opening hours: each day (Monday 0) with a start and end, no two overlapping on a day."""
    if not isinstance(value, list) or len(value) > 50:
        raise Rejected("hours", "invalid_booking_hours")
    out = []
    for h in value:
        if not isinstance(h, dict):
            raise Rejected("hours", "invalid_booking_hours")
        day = number(h.get("day"), "hours", 0, 6)
        start, end = _clock(h.get("start")), _clock(h.get("end"))
        if end <= start:
            raise Rejected("hours", "invalid_booking_hours")
        out.append({"day": day, "start": start.strftime("%H:%M"), "end": end.strftime("%H:%M")})
    out.sort(key=lambda h: (h["day"], h["start"]))
    for a, b in zip(out, out[1:]):
        if a["day"] == b["day"] and b["start"] < a["end"]:
            raise Rejected("hours", "invalid_booking_hours")
    return out


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


def openings(hours_: list[dict[str, Any]], tz: str, first: date, last: date) -> Iterable[tuple[datetime, datetime]]:
    """Each stretch of opening hours from ``first`` to ``last``, as aware times."""
    where = ZoneInfo(tz)
    day = first
    while day <= last:
        for h in hours_:
            if h["day"] == day.weekday():
                yield (datetime.combine(day, _clock(h["start"]), where),
                       datetime.combine(day, _clock(h["end"]), where))
        day += timedelta(days=1)


def fits(hours_: list[dict[str, Any]], tz: str, starts: datetime, ends: datetime) -> bool:
    """Whether a booking falls wholly inside one stretch of opening hours."""
    local = starts.astimezone(ZoneInfo(tz)).date()
    return any(o <= starts and ends <= c for o, c in openings(hours_, tz, local, local))


def slots(hours_: list[dict[str, Any]], tz: str, first: date, last: date, minutes: int, step: int
          ) -> Iterable[tuple[datetime, datetime]]:
    """Every slot of ``minutes`` that fits in the opening hours, starting each ``step`` minutes."""
    length, every = timedelta(minutes=minutes), timedelta(minutes=step)
    for o, c in openings(hours_, tz, first, last):
        at = o
        while at + length <= c:
            yield at, at + length
            at += every


def local(at: datetime, tz: str) -> str:
    return at.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M")
