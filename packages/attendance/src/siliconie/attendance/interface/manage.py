"""A place's attendance, for its HR people (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, command, page_of, query

from ..application import claims, days
from ..application.ports import everyone, refusals, store, today
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, CONFIGURE = "attendance.read", "attendance.manage", "attendance.configure"
PERMISSIONS = [READ, WRITE, CONFIGURE]


@dataclass
class One:
    id: UUID


@dataclass
class Period:
    start: date | None = None  # today unless said
    end: date | None = None  # the same day unless said
    person: UUID | None = None
    status: str = ""  # present, late, half_day or absent


def period(ctx: Context, data: Any, most: int) -> tuple[date, date]:
    start = data.start or today(ctx)
    return rules.span(start, data.end or start, most)


@query("attendance.day.list", permission=READ, audiences=MANAGE)
def day_list(ctx: Context, data: Period) -> dict[str, Any]:
    """Days kept between two days (at most 62), by person or status."""
    with refusals():
        start, end = period(ctx, data, 62)
        if data.status and data.status not in e.DAY_STATUSES:
            raise Rejected("status", "invalid_day_status")
    found = store().days.between(ctx.container.id, start, end, people=[data.person] if data.person else None,
                                 status=data.status)
    return {"start": start, "end": end, "items": shapes.days(found)}


@dataclass
class Record:
    person: UUID
    day: date
    check_in_at: datetime | None = None
    check_out_at: datetime | None = None
    break_minutes: int | None = None
    status: str | None = None  # left out: present or late, from when they came in
    note: str | None = None


@command("attendance.day.record", permission=WRITE, audiences=MANAGE)
def day_record(ctx: Context, data: Record) -> dict[str, Any]:
    """Set a person's day: when they forgot to check in or out, were absent, or to correct it. A day on a timesheet
    that was sent or approved is held."""
    given = {k: getattr(data, k) for k in ("check_in_at", "check_out_at", "break_minutes", "status", "note")
             if getattr(data, k) is not None}
    with refusals():
        return shapes.days([days.record(ctx, data.person, data.day, given)])[0]


@command("attendance.day.remove", permission=WRITE, audiences=MANAGE)
def day_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        days.remove(ctx, data.id)
    return {"removed": True}


@query("attendance.today.show", permission=READ, audiences=MANAGE)
def today_show(ctx: Context) -> dict[str, Any]:
    """Who came in today, who is still in, and who of the staff has not come."""
    day = today(ctx)
    kept = store().days.between(ctx.container.id, day, day)
    came = {d.person_id for d in kept}
    off = {p for p in everyone(ctx.container.id) if p not in came}
    missing = [p for p in off if day not in days.days_off(ctx.container.id, p, day, day)]
    who = shapes.names(missing)
    return {"day": day, "in": sum(1 for d in kept if d.check_in_at and not d.check_out_at),
            "late": sum(1 for d in kept if d.status == e.LATE), "items": shapes.days(kept),
            "not_in": [{"person": p, "name": who.get(p, "")} for p in missing]}


@query("attendance.report.show", permission=READ, audiences=MANAGE)
def report_show(ctx: Context, data: Period) -> dict[str, Any]:
    """Each person's period (at most 92 days): days worked, late, absent and off, minutes worked and of approved
    overtime. Everyone on the staff, and anyone with days kept."""
    with refusals():
        start, end = period(ctx, data, 92)
    if data.person:
        people = [data.person]
    else:
        people = list(dict.fromkeys([*everyone(ctx.container.id),
                                     *(d.person_id for d in store().days.between(ctx.container.id, start, end))]))
    who = shapes.names(people)
    rows = [{"person": p, "name": who.get(p, ""), **days.tally(ctx, p, start, end)} for p in people[:500]]
    return {"start": start, "end": end, "items": sorted(rows, key=lambda r: r["name"].lower())}


@dataclass
class Claims(Page):
    status: str = ""
    person: UUID | None = None


@query("attendance.overtime.list", permission=READ, audiences=MANAGE)
def overtime_list(ctx: Context, data: Claims) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().overtimes.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.OVERTIME_STATUSES else "",
        person=data.person), data, lambda o: o)
    return {**out, "items": shapes.overtimes(out["items"])}


@dataclass
class Decide:
    id: UUID
    answer: str  # approve or reject
    note: str = ""  # needed to reject


@command("attendance.overtime.decide", permission=WRITE, audiences=MANAGE)
def overtime_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.overtimes([claims.decide_overtime(ctx, data.id, data.answer, data.note, as_staff=True)])[0]


@query("attendance.sheet.list", permission=READ, audiences=MANAGE)
def sheet_list(ctx: Context, data: Claims) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().sheets.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.SHEET_STATUSES else "",
        person=data.person), data, lambda s: s)
    return {**out, "items": shapes.sheets(out["items"])}


@query("attendance.sheet.show", permission=READ, audiences=MANAGE)
def sheet_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        s = claims.sheet(ctx, data.id)
    found = store().days.between(ctx.container.id, s.start_on, s.end_on, people=[s.person_id])
    return {**shapes.sheets([s])[0], "days": shapes.days(found)}


@command("attendance.sheet.decide", permission=WRITE, audiences=MANAGE)
def sheet_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.sheets([claims.decide_sheet(ctx, data.id, data.answer, data.note, as_staff=True)])[0]


@dataclass
class Reopen:
    id: UUID
    note: str


@command("attendance.sheet.reopen", permission=CONFIGURE, audiences=MANAGE)
def sheet_reopen(ctx: Context, data: Reopen) -> dict[str, Any]:
    """Send an approved timesheet back so its days can be corrected."""
    with refusals():
        return shapes.sheets([claims.reopen(ctx, data.id, data.note)])[0]


OPERATIONS = [day_list, day_record, day_remove, today_show, report_show, overtime_list, overtime_decide, sheet_list,
              sheet_show, sheet_decide, sheet_reopen]
