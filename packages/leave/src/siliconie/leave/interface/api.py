"""For other packages, such as attendance and payroll: who is on leave when.

    from siliconie.leave.interface import api as leave

    leave.on_leave(place, person, day)      # the kind's name and whether it is paid, or None
    leave.days_off(place, person, start, end)   # {day: {"kind", "paid", "half"}}
    leave.holidays(place, start, end)            # the place's holidays: {day: name}
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import registry
from siliconie.kernel.settings import resolve

from ..application import book
from ..application.ports import store
from ..application.requests import WORKING


def days_off(place: UUID, person: UUID, start: date, end: date) -> dict[date, dict[str, Any]]:
    """The working days a person is on approved leave: weekends and holidays inside it are not leave."""
    found = store().requests.away(place, start, end, people=[person])
    kinds = {k.id: k for k in store().kinds.many({r.kind_id for r in found})}
    where = registry.one("kernel.container_directory").resolve(place)
    working = set((resolve("leave.working_days", where) if where else None) or WORKING)
    holidays = book.holidays(place, start, end)
    out: dict[date, dict[str, Any]] = {}
    for r in found:
        at = max(r.start_on, start)
        while at <= min(r.end_on, end):
            if at.weekday() not in working or at in holidays:
                at += timedelta(days=1)
                continue
            k = kinds.get(r.kind_id)
            half = (at == r.start_on and r.start_half) or (at == r.end_on and r.end_half)
            out[at] = {"kind": k.name if k else "", "paid": k.paid if k else True, "half": half}
            at += timedelta(days=1)
    return out


def on_leave(place: UUID, person: UUID, day: date) -> dict[str, Any] | None:
    return days_off(place, person, day, day).get(day)


def holidays(place: UUID, start: date, end: date) -> dict[date, str]:
    return {h.day: h.name for h in store().holidays.between(place, start, end)}
