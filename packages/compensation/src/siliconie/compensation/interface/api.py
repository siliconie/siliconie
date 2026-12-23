"""For other packages, such as payroll: what someone is paid.

    from siliconie.compensation.interface import api as compensation

    compensation.pay_on(place, person, day)        # lines in force that day, with bonuses paid on it
    compensation.bonuses(place, person, start, end) # bonuses paid in a period
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e
from ..domain import rules


def _line(x: e.Line) -> dict[str, Any]:
    return {"id": x.id, "kind": x.kind, "name": x.name, "amount": x.amount, "currency": x.currency,
            "frequency": x.frequency, "start_on": x.start_on, "end_on": x.end_on,
            "monthly": rules.monthly(x.amount, x.frequency)}  # what it comes to in a month; a bonus counts nothing


def pay_on(place: UUID, person: UUID, day: date) -> list[dict[str, Any]]:
    return [_line(x) for x in store().lines.on(place, person, day)]


def bonuses(place: UUID, person: UUID, start: date, end: date) -> list[dict[str, Any]]:
    return [_line(x) for x in store().lines.of(place, person) if x.kind == e.BONUS and start <= x.start_on <= end]
