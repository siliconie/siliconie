"""A member's own attendance (``member``): checking in and out, their days, overtime and timesheets; and for
managers, their team's."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from siliconie.kernel import Context, command, page_of, query

from ..application import claims, days
from ..application.ports import refusals, store, team_of, today
from ..domain import entities as e
from . import shapes
from .manage import Claims, Decide, One, Period, period

MEMBER = ["member"]
OWN = "attendance.own"
PERMISSIONS = [OWN]


@dataclass
class Where:
    where: str = ""  # where they are, as the app says it: a place name or coordinates


@query("attendance.me.today", permission=OWN, audiences=MEMBER)
def me_today(ctx: Context) -> dict[str, Any]:
    found = store().days.open_of(ctx.container.id, ctx.actor.id) or store().days.find(
        ctx.container.id, ctx.actor.id, today(ctx))
    return {"day": today(ctx), "today": shapes.days([found])[0] if found else None}


@command("attendance.me.check_in", permission=OWN, audiences=MEMBER)
def me_check_in(ctx: Context, data: Where) -> dict[str, Any]:
    with refusals():
        days.member(ctx, ctx.actor.id)
        return shapes.days([days.check_in(ctx, data.where)])[0]


@command("attendance.me.check_out", permission=OWN, audiences=MEMBER)
def me_check_out(ctx: Context, data: Where) -> dict[str, Any]:
    with refusals():
        return shapes.days([days.check_out(ctx, data.where)])[0]


@query("attendance.me.days", permission=OWN, audiences=MEMBER)
def me_days(ctx: Context, data: Period) -> dict[str, Any]:
    """Your days between two days (at most 62), with your totals."""
    with refusals():
        start, end = period(ctx, data, 62)
    found = store().days.between(ctx.container.id, start, end, people=[ctx.actor.id])
    return {"start": start, "end": end, "items": shapes.days(found),
            "totals": days.tally(ctx, ctx.actor.id, start, end)}


@dataclass
class AskOvertime:
    day: date
    minutes: int
    reason: str


@command("attendance.me.overtime.ask", permission=OWN, audiences=MEMBER)
def me_overtime_ask(ctx: Context, data: AskOvertime) -> dict[str, Any]:
    """Ask for overtime on a day you checked out, up to what you worked beyond a normal day."""
    with refusals():
        return shapes.overtimes([claims.ask_overtime(ctx, data.day, data.minutes, data.reason)])[0]


@query("attendance.me.overtime.list", permission=OWN, audiences=MEMBER)
def me_overtime_list(ctx: Context, data: Claims) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().overtimes.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.OVERTIME_STATUSES else "",
        person=ctx.actor.id), data, lambda o: o)
    return {**out, "items": shapes.overtimes(out["items"])}


@command("attendance.me.overtime.cancel", permission=OWN, audiences=MEMBER)
def me_overtime_cancel(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        return shapes.overtimes([claims.cancel_overtime(ctx, data.id)])[0]


@dataclass
class Span:
    start: date
    end: date


@command("attendance.me.sheet.start", permission=OWN, audiences=MEMBER)
def me_sheet_start(ctx: Context, data: Span) -> dict[str, Any]:
    """A draft timesheet for up to 31 days, counted from your days."""
    with refusals():
        return shapes.sheets([claims.start_sheet(ctx, data.start, data.end)])[0]


@command("attendance.me.sheet.submit", permission=OWN, audiences=MEMBER)
def me_sheet_submit(ctx: Context, data: One) -> dict[str, Any]:
    """Send it to your manager, or HR. Its days are held until it is decided."""
    with refusals():
        return shapes.sheets([claims.submit(ctx, data.id)])[0]


@command("attendance.me.sheet.remove", permission=OWN, audiences=MEMBER)
def me_sheet_remove(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        claims.drop(ctx, data.id)
    return {"removed": True}


@query("attendance.me.sheets", permission=OWN, audiences=MEMBER)
def me_sheets(ctx: Context, data: Claims) -> dict[str, Any]:
    out = page_of(ctx, lambda after, limit: store().sheets.page(
        ctx.container.id, after, limit, status=data.status if data.status in e.SHEET_STATUSES else "",
        person=ctx.actor.id), data, lambda s: s)
    return {**out, "items": shapes.sheets(out["items"])}


# -- managers -------------------------------------------------------------------------------------------------------
@query("attendance.team.today", permission=OWN, audiences=MEMBER)
def team_today(ctx: Context) -> dict[str, Any]:
    """Who of the people you manage came in today."""
    team = team_of(ctx.container.id, ctx.actor.id)
    day = today(ctx)
    found = store().days.between(ctx.container.id, day, day, people=team) if team else []
    came = {d.person_id for d in found}
    who = shapes.names(team)
    return {"day": day, "items": shapes.days(found, private=False),
            "not_in": [{"person": p, "name": who.get(p, "")} for p in team if p not in came]}


@query("attendance.team.overtime", permission=OWN, audiences=MEMBER)
def team_overtime(ctx: Context, data: Claims) -> dict[str, Any]:
    """Overtime you decide, as their manager: waiting unless a status is given."""
    status = data.status if data.status in e.OVERTIME_STATUSES else e.PENDING
    out = page_of(ctx, lambda after, limit: store().overtimes.page(
        ctx.container.id, after, limit, status=status, approver=ctx.actor.id), data, lambda o: o)
    return {**out, "items": shapes.overtimes(out["items"])}


@command("attendance.team.overtime.decide", permission=OWN, audiences=MEMBER)
def team_overtime_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.overtimes([claims.decide_overtime(ctx, data.id, data.answer, data.note, as_staff=False)])[0]


@query("attendance.team.sheets", permission=OWN, audiences=MEMBER)
def team_sheets(ctx: Context, data: Claims) -> dict[str, Any]:
    """Timesheets you decide, as their manager: sent ones unless a status is given."""
    status = data.status if data.status in e.SHEET_STATUSES else e.SUBMITTED
    out = page_of(ctx, lambda after, limit: store().sheets.page(
        ctx.container.id, after, limit, status=status, approver=ctx.actor.id), data, lambda s: s)
    return {**out, "items": shapes.sheets(out["items"])}


@command("attendance.team.sheet.decide", permission=OWN, audiences=MEMBER)
def team_sheet_decide(ctx: Context, data: Decide) -> dict[str, Any]:
    with refusals():
        return shapes.sheets([claims.decide_sheet(ctx, data.id, data.answer, data.note, as_staff=False)])[0]


OPERATIONS = [me_today, me_check_in, me_check_out, me_days, me_overtime_ask, me_overtime_list, me_overtime_cancel,
              me_sheet_start, me_sheet_submit, me_sheet_remove, me_sheets, team_today, team_overtime,
              team_overtime_decide, team_sheets, team_sheet_decide]
