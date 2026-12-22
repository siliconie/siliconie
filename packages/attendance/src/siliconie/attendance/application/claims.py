"""Overtime people ask to be paid, and timesheets they send for a period; their manager, or HR, decides."""
from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import days
from .events import Asked, Decided
from .ports import approver_of, as_uuid, now, store, today

LONGEST_SHEET = 31


def _by(ctx: Context) -> UUID | None:
    return None if ctx.actor.system else ctx.actor.id


def _decision(ctx: Context, thing: Any, answer: str, note: Any, *, as_staff: bool) -> str:
    """Checks shared by overtime and sheets; answers the note."""
    if answer not in ("approve", "reject"):
        raise Rejected("answer", "invalid_answer")
    if thing.person_id == ctx.actor.id:
        raise Refused("own_claim")
    if not as_staff and thing.approver_id != ctx.actor.id:
        raise Refused("no_such_claim")
    said = rules.text(note, "note", 1000)
    if answer == "reject" and not said:
        raise Rejected("note", "required")
    return said


# -- overtime -------------------------------------------------------------------------------------------------------
def overtime(ctx: Context, overtime_id: Any) -> e.Overtime:
    found = store().overtimes.get(as_uuid(overtime_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_claim")
    return found


def ask_overtime(ctx: Context, day: date, minutes: Any, reason: Any) -> e.Overtime:
    """Ask for overtime on a day you checked out: no more than you worked beyond a normal day."""
    d = store().days.find(ctx.container.id, ctx.actor.id, day)
    if d is None or d.check_out_at is None:
        raise Refused("no_finished_day")
    asked = rules.minutes(minutes, "minutes", 720)
    if asked == 0:
        raise Rejected("minutes", "out_of_range")
    if asked > rules.worked(d) - int(days.setting(ctx, "day_minutes", days.DAY_MINUTES)):
        raise Refused("more_than_worked")
    if store().overtimes.active_on(ctx.container.id, ctx.actor.id, day) is not None:
        raise Refused("overtime_exists")
    o = e.Overtime(id=new_id(), container_id=ctx.container.id, person_id=ctx.actor.id, day=day, minutes=asked,
                   reason=rules.text(reason, "reason", 1000, needed=True),
                   approver_id=approver_of(ctx.container.id, ctx.actor.id), created_at=now())
    store().overtimes.add(o)
    ctx.emit(Asked(what="overtime", id=o.id, person=o.person_id, container=o.container_id, approver=o.approver_id))
    return o


def decide_overtime(ctx: Context, overtime_id: Any, answer: str, note: Any, *, as_staff: bool) -> e.Overtime:
    o = overtime(ctx, overtime_id)
    said = _decision(ctx, o, answer, note, as_staff=as_staff)
    o = store().overtimes.locked(o.id)
    if o.status != e.PENDING:
        raise Refused("claim_not_pending")
    o.status = e.APPROVED if answer == "approve" else e.REJECTED
    o.decided_by, o.decided_at, o.decision_note = _by(ctx), now(), said
    store().overtimes.save(o)
    ctx.emit(Decided(what="overtime", id=o.id, person=o.person_id, container=o.container_id, status=o.status,
                     by=o.decided_by))
    return o


def cancel_overtime(ctx: Context, overtime_id: Any) -> e.Overtime:
    o = overtime(ctx, overtime_id)
    if o.person_id != ctx.actor.id:
        raise Refused("no_such_claim")
    o = store().overtimes.locked(o.id)
    if o.status != e.PENDING:
        raise Refused("claim_not_pending")
    o.status, o.decided_at = e.CANCELLED, now()
    store().overtimes.save(o)
    return o


# -- timesheets -----------------------------------------------------------------------------------------------------
def sheet(ctx: Context, sheet_id: Any) -> e.Sheet:
    found = store().sheets.get(as_uuid(sheet_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_sheet")
    return found


def count(ctx: Context, s: e.Sheet) -> None:
    for key, value in days.tally(ctx, s.person_id, s.start_on, s.end_on).items():
        setattr(s, key, value)


def start_sheet(ctx: Context, start: date | None, end: date | None) -> e.Sheet:
    """A draft timesheet for a period of at most 31 days, not past today, not overlapping another."""
    start, end = rules.span(start, end, LONGEST_SHEET)
    if end > today(ctx):
        raise Rejected("end", "in_the_future")
    others = [x for x in store().sheets.overlapping(ctx.container.id, ctx.actor.id, start, end)
              if x.status != e.REJECTED]
    if others:
        raise Refused("sheet_overlaps")
    s = e.Sheet(id=new_id(), container_id=ctx.container.id, person_id=ctx.actor.id, start_on=start, end_on=end,
                created_at=now())
    count(ctx, s)
    store().sheets.add(s)
    return s


def mine(ctx: Context, sheet_id: Any) -> e.Sheet:
    s = sheet(ctx, sheet_id)
    if s.person_id != ctx.actor.id:
        raise Refused("no_such_sheet")
    return store().sheets.locked(s.id)


def submit(ctx: Context, sheet_id: Any) -> e.Sheet:
    """Send a draft or rejected timesheet: its totals are counted again and its days are held until decided."""
    s = mine(ctx, sheet_id)
    if s.status not in (e.DRAFT, e.REJECTED):
        raise Refused("sheet_sent")
    count(ctx, s)
    s.status, s.submitted_at = e.SUBMITTED, now()
    s.approver_id = approver_of(ctx.container.id, s.person_id)
    s.decided_by = s.decided_at = None
    s.decision_note = ""
    store().days.hold(ctx.container.id, s.person_id, s.start_on, s.end_on, s.id)
    store().sheets.save(s)
    ctx.emit(Asked(what="sheet", id=s.id, person=s.person_id, container=s.container_id, approver=s.approver_id))
    return s


def decide_sheet(ctx: Context, sheet_id: Any, answer: str, note: Any, *, as_staff: bool) -> e.Sheet:
    s = sheet(ctx, sheet_id)
    said = _decision(ctx, s, answer, note, as_staff=as_staff)
    s = store().sheets.locked(s.id)
    if s.status != e.SUBMITTED:
        raise Refused("sheet_not_sent")
    s.status = e.APPROVED if answer == "approve" else e.REJECTED
    s.decided_by, s.decided_at, s.decision_note = _by(ctx), now(), said
    if s.status == e.REJECTED:
        store().days.let_go(s.id)
    store().sheets.save(s)
    ctx.emit(Decided(what="sheet", id=s.id, person=s.person_id, container=s.container_id, status=s.status,
                     by=s.decided_by))
    return s


def reopen(ctx: Context, sheet_id: Any, note: Any) -> e.Sheet:
    """HR send an approved timesheet back, so its days can be corrected; it is sent again after."""
    s = store().sheets.locked(sheet(ctx, sheet_id).id)
    if s.status != e.APPROVED:
        raise Refused("sheet_not_approved")
    s.status, s.decided_by, s.decided_at = e.REJECTED, _by(ctx), now()
    s.decision_note = rules.text(note, "note", 1000, needed=True)
    store().days.let_go(s.id)
    store().sheets.save(s)
    ctx.emit(Decided(what="sheet", id=s.id, person=s.person_id, container=s.container_id, status=s.status,
                     by=s.decided_by))
    return s


def drop(ctx: Context, sheet_id: Any) -> None:
    s = mine(ctx, sheet_id)
    if s.status not in (e.DRAFT, e.REJECTED):
        raise Refused("sheet_sent")
    store().sheets.remove(s.id)
