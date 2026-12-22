"""For other packages, such as payroll: what a person worked.

    from siliconie.attendance.interface import api as attendance

    attendance.approved_sheets(place, start, end)   # approved timesheets overlapping a period
"""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from ..application.ports import store
from ..domain import entities as e


def approved_sheets(place: UUID, start: date, end: date) -> list[dict[str, Any]]:
    out = []
    for s in store().sheets.page(place, None, 5000, status=e.APPROVED):
        if s.start_on <= end and s.end_on >= start:
            out.append({"id": s.id, "person": s.person_id, "start_on": s.start_on, "end_on": s.end_on,
                        "minutes": s.minutes, "overtime_minutes": s.overtime_minutes, "days_worked": s.days_worked,
                        "days_absent": s.days_absent})
    return out
