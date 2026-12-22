"""Attendance's rules: what a value may be, how long a day was, and how late someone came."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from .entities import ABSENT, Day
from .errors import Rejected


def text(value: Any, field: str, most: int, *, needed: bool = False) -> str:
    said = str(value or "").strip()
    if needed and not said:
        raise Rejected(field, "required")
    if len(said) > most:
        raise Rejected(field, "too_long")
    return said


def minutes(value: Any, field: str, most: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= most:
        raise Rejected(field, "out_of_range")
    return value


def clock(value: Any, field: str) -> time:
    """A time of day written HH:MM."""
    try:
        hours, mins = str(value).split(":")
        return time(int(hours), int(mins))
    except (TypeError, ValueError):
        raise Rejected(field, "invalid_clock") from None


def span(start: date | None, end: date | None, most: int) -> tuple[date, date]:
    if start is None or end is None:
        raise Rejected("start" if start is None else "end", "required")
    if end < start or (end - start).days >= most:
        raise Rejected("end", "invalid_period")
    return start, end


def worked(d: Day) -> int:
    """Minutes worked: from check-in to check-out, less the break."""
    if d.check_in_at is None or d.check_out_at is None:
        return 0
    return max(0, int((d.check_out_at - d.check_in_at).total_seconds() // 60) - d.break_minutes)


def lateness(arrived: datetime, start: datetime, grace: int) -> int:
    """Minutes late, counted from the start; within the grace minutes is on time."""
    late = int((arrived - start).total_seconds() // 60)
    return late if late > grace else 0


def check_times(check_in: datetime | None, check_out: datetime | None, status: str) -> None:
    if check_out is not None and check_in is None:
        raise Rejected("check_in_at", "required")
    if check_in is not None and check_out is not None:
        if check_out <= check_in:
            raise Rejected("check_out_at", "out_before_in")
        if check_out - check_in > timedelta(hours=24):
            raise Rejected("check_out_at", "day_too_long")
    if status == ABSENT and check_in is not None:
        raise Rejected("status", "absent_with_times")


def days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]
