"""Checking in and out, staff recording days, and counting a period."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import CheckedIn
from .ports import as_uuid, days_off, holidays, now, shift_start, store, today, zone

DAY_STARTS, GRACE, DAY_MINUTES, WORKING = "08:00", 10, 480, [0, 1, 2, 3, 4]
LONGEST_OPEN = timedelta(hours=20)


def setting(ctx: Context, key: str, default: Any) -> Any:
    found = ctx.settings(f"attendance.{key}")
    return default if found is None else found


def member(ctx: Context, person: Any) -> UUID:
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "attendance_not_a_member")
    return who


def start_on(ctx: Context, person: UUID, day: date) -> datetime:
    """When work starts for this person on this day: their shift if they have one, else the place's start."""
    tz = zone(ctx)
    midnight = datetime.combine(day, datetime.min.time(), tzinfo=tz)
    found = shift_start(ctx.container.id, person, midnight, midnight + timedelta(days=1))
    if found is not None:
        return found
    return datetime.combine(day, rules.clock(setting(ctx, "day_starts", DAY_STARTS), "day_starts"), tzinfo=tz)


def judge(ctx: Context, d: e.Day) -> None:
    """Late or present, from when they came in."""
    if d.check_in_at is None:
        return
    d.late_minutes = rules.lateness(d.check_in_at, start_on(ctx, d.person_id, d.day),
                                    int(setting(ctx, "grace_minutes", GRACE)))
    if d.status in (e.PRESENT, e.LATE):
        d.status = e.LATE if d.late_minutes else e.PRESENT


def held(d: e.Day) -> None:
    if d.sheet_id is not None:
        raise Refused("day_on_a_sheet")


def check_in(ctx: Context, where: Any) -> e.Day:
    at = now()
    day = at.astimezone(zone(ctx)).date()
    found = store().days.open_of(ctx.container.id, ctx.actor.id)
    if found is not None and at - found.check_in_at < LONGEST_OPEN:
        raise Refused("already_checked_in")
    if store().days.find(ctx.container.id, ctx.actor.id, day, lock=True) is not None:
        raise Refused("day_already_kept")
    d = e.Day(id=new_id(), container_id=ctx.container.id, person_id=ctx.actor.id, day=day, check_in_at=at,
              where_in=rules.text(where, "where", 200), changed_by=ctx.actor.id)
    judge(ctx, d)
    store().days.add(d)
    ctx.emit(CheckedIn(day=d.id, person=d.person_id, container=d.container_id, late_minutes=d.late_minutes))
    return d


def check_out(ctx: Context, where: Any) -> e.Day:
    at = now()
    found = store().days.open_of(ctx.container.id, ctx.actor.id)
    if found is None:
        raise Refused("not_checked_in")
    if at - found.check_in_at >= LONGEST_OPEN:
        raise Refused("forgot_to_check_out")
    held(found)
    found.check_out_at, found.where_out = at, rules.text(where, "where", 200)
    store().days.save(found)
    return found


def record(ctx: Context, person: Any, day: date, given: dict[str, Any]) -> e.Day:
    """Staff set a person's day: times, break, status and a note."""
    who = member(ctx, person)
    found = store().days.find(ctx.container.id, who, day, lock=True)
    if found is None:
        found = e.Day(id=new_id(), container_id=ctx.container.id, person_id=who, day=day, source=e.STAFF)
        adding = True
    else:
        held(found)
        adding = False
    for key in ("check_in_at", "check_out_at"):
        if key in given:
            setattr(found, key, given[key])
    if "break_minutes" in given:
        found.break_minutes = rules.minutes(given["break_minutes"], "break_minutes", 600)
    if "note" in given:
        found.note = rules.text(given["note"], "note", 500)
    if "status" in given:
        if given["status"] not in e.DAY_STATUSES:
            raise Rejected("status", "invalid_day_status")
        found.status = given["status"]
    rules.check_times(found.check_in_at, found.check_out_at, found.status)
    if found.check_in_at is not None and found.check_in_at.astimezone(zone(ctx)).date() != day:
        raise Rejected("check_in_at", "not_that_day")
    if "status" not in given:
        judge(ctx, found)  # staff who set a status keep it, as when someone was out on the place's business
    elif found.status != e.LATE:
        found.late_minutes = 0
    found.source, found.changed_by = e.STAFF, ctx.actor.id
    (store().days.add if adding else store().days.save)(found)
    return found


def remove(ctx: Context, day_id: Any) -> None:
    found = store().days.get(as_uuid(day_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_day")
    held(found)
    store().days.remove(found.id)


def tally(ctx: Context, person: UUID, start: date, end: date) -> dict[str, Any]:
    """A person's period: days worked and late, absent working days (not on leave or a holiday, and not after
    today), days off, and minutes worked and of approved overtime."""
    kept = {d.day: d for d in store().days.between(ctx.container.id, start, end, people=[person])}
    working = set(setting(ctx, "working_days", WORKING))
    off = days_off(ctx.container.id, person, start, end)
    closed = holidays(ctx.container.id, start, end)
    last = today(ctx)
    out = {"days_worked": 0, "days_late": 0, "days_absent": 0, "days_off": 0, "minutes": 0}
    for day in rules.days(start, end):
        d = kept.get(day)
        if d is not None and d.status != e.ABSENT:
            out["days_worked"] += 1
            out["days_late"] += d.status == e.LATE
            out["minutes"] += rules.worked(d)
        elif day in off:
            out["days_off"] += 1
        elif d is not None or (day.weekday() in working and day not in closed and day < last):
            out["days_absent"] += 1
    out["overtime_minutes"] = store().overtimes.approved_between(ctx.container.id, person, start, end)
    return out
