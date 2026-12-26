"""Raising defects, giving them out, fixing, checking and closing them, and the liability period."""
from __future__ import annotations

from collections import Counter as Tally
from datetime import date
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Assigned, Closed, Disputed, Fixed
from .ports import as_uuid, local_today, members, now, store


def _note(d: e.Defect, ctx: Context, what: str, note: str = "") -> None:
    d.history = [*d.history, {"at": now().isoformat(), "by": str(ctx.actor.id), "what": what, "note": note}][-100:]


def _day(value: Any, name: str, ctx: Context, *, from_today: bool = False) -> date | None:
    try:
        d = value if isinstance(value, date) else date.fromisoformat(str(value)) if value else None
    except ValueError:
        raise Rejected(name, "invalid_date") from None
    if d is not None and from_today and d < local_today(ctx):
        raise Rejected(name, "due_before_today")
    return d


def set_period(ctx: Context, key: Any, given: dict[str, Any]) -> e.Period:
    pid = as_uuid(key, "id")
    if pid is None:
        about = rules.about(given.get("about"))
        if store().periods.for_about(ctx.container.id, rules.key(about)) is not None:
            raise Refused("liability_period_exists")
        p = e.Period(id=new_id(), container_id=ctx.container.id, about=about, name="", handed_over_on=date.min,
                     months=12, ends_on=date.min)
    else:
        p = store().periods.get(pid)
        if p is None or p.container_id != ctx.container.id:
            raise Refused("no_such_liability_period")
    if "name" in given or pid is None:
        p.name = rules.text(given.get("name", p.name), "name", 120, needed=True)
    if "handed_over_on" in given or pid is None:
        p.handed_over_on = _day(given.get("handed_over_on"), "handed_over_on", ctx) or local_today(ctx)
    if "months" in given:
        try:
            p.months = int(given["months"])
        except (TypeError, ValueError):
            raise Rejected("months", "invalid_months") from None
        if not 1 <= p.months <= 120:
            raise Rejected("months", "invalid_months")
    if "notes" in given:
        p.notes = rules.text(given["notes"], "notes", 2000)
    p.ends_on = rules.add_months(p.handed_over_on, p.months)
    (store().periods.add if pid is None else store().periods.save)(p)
    ctx.changed("defects.period", resource=p.id)
    return p


def raise_defect(ctx: Context, given: dict[str, Any]) -> e.Defect:
    if not members().in_place(ctx.container.id, ctx.actor.id):
        raise Refused("not_your_place_to_raise")
    about = rules.about(given["about"]) if given.get("about") is not None else {}
    at = now()
    d = e.Defect(id=new_id(), container_id=ctx.container.id,
                 number=f"DEF-{at.year}-{store().counters.next(ctx.container.id, at.year):05d}",
                 title=rules.text(given.get("title"), "title", 200, needed=True),
                 location=rules.text(given.get("location"), "location", 200), about=about,
                 trade=rules.text(given.get("trade"), "trade", 60).lower(),
                 priority=rules.priority(given.get("priority")),
                 description=rules.text(given.get("description"), "description", 3000),
                 photos=rules.photos(given.get("photos") or []), raised_by=ctx.actor.id, raised_at=at)
    period = store().periods.for_about(d.container_id, rules.key(about)) if about else None
    if period is not None:
        d.in_liability = period.handed_over_on <= local_today(ctx) <= period.ends_on
    _note(d, ctx, "raised")
    store().defects.add(d)
    ctx.changed("defects.defect", resource=d.id)
    return d


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Defect:
    did = as_uuid(key, "id")
    d = (store().defects.locked(did) if lock else store().defects.get(did)) if did else None
    if d is None or d.container_id != ctx.container.id:
        raise Refused("no_such_defect")
    return d


def assign(ctx: Context, key: Any, to: Any, due: Any, priority: Any) -> e.Defect:
    d = get(ctx, key, lock=True)
    if d.status != e.OPEN:
        raise Refused(f"defect_{d.status}")
    who = as_uuid(to, "assignee")
    if who is None or not members().in_place(d.container_id, who):
        raise Rejected("assignee", "not_in_this_place")
    d.due_on = _day(due, "due_on", ctx, from_today=True) if due is not None else d.due_on
    if priority is not None:
        d.priority = rules.priority(priority)
    changed = who != d.assignee_id
    d.assignee_id, d.disputed = who, ""
    _note(d, ctx, "assigned", str(who))
    store().defects.save(d)
    if changed:
        ctx.emit(Assigned(defect=d.id, container=d.container_id, to=who))
    ctx.changed("defects.defect", resource=d.id)
    return d


def _fix(ctx: Context, d: e.Defect, note: Any, photos: Any) -> e.Defect:
    if d.status != e.OPEN:
        raise Refused(f"defect_{d.status}")
    d.status, d.fixed_by, d.fixed_at = e.FIXED, ctx.actor.id, now()
    d.fix_note = rules.text(note, "note", 2000, needed=True)
    d.fix_photos = rules.photos(photos or [], "photos")
    d.disputed = ""
    _note(d, ctx, "fixed", d.fix_note)
    store().defects.save(d)
    ctx.emit(Fixed(defect=d.id, container=d.container_id))
    ctx.changed("defects.defect", resource=d.id)
    return d


def fix(ctx: Context, key: Any, note: Any, photos: Any) -> e.Defect:
    return _fix(ctx, get(ctx, key, lock=True), note, photos)


def _own(ctx: Context, key: Any) -> e.Defect:
    did = as_uuid(key, "id")
    d = store().defects.locked(did) if did else None
    if d is None or d.container_id != ctx.container.id or d.assignee_id != ctx.actor.id:
        raise Refused("no_such_defect")
    return d


def my_fix(ctx: Context, key: Any, note: Any, photos: Any) -> e.Defect:
    return _fix(ctx, _own(ctx, key), note, photos)


def dispute(ctx: Context, key: Any, reason: Any) -> e.Defect:
    """Whoever it was given to says it isn't theirs to fix, and why; staff reassign or withdraw it."""
    d = _own(ctx, key)
    if d.status != e.OPEN:
        raise Refused(f"defect_{d.status}")
    d.disputed = rules.text(reason, "reason", 1000, needed=True)
    _note(d, ctx, "disputed", d.disputed)
    store().defects.save(d)
    ctx.emit(Disputed(defect=d.id, container=d.container_id))
    ctx.changed("defects.defect", resource=d.id)
    return d


def check(ctx: Context, key: Any, ok: bool, note: Any) -> e.Defect:
    """Look at the fix: close it, or reopen it with why. Whoever fixed it never closes it."""
    d = get(ctx, key, lock=True)
    if d.status != e.FIXED:
        raise Refused("defect_not_fixed" if d.status == e.OPEN else f"defect_{d.status}")
    if d.fixed_by == ctx.actor.id:
        raise Refused("check_someone_elses_fix")
    if ok:
        d.status, d.closed_by, d.closed_at = e.CLOSED, ctx.actor.id, now()
        _note(d, ctx, "closed", rules.text(note, "note", 1000))
        ctx.emit(Closed(defect=d.id, container=d.container_id, raised_by=d.raised_by))
    else:
        why = rules.text(note, "note", 1000, needed=True)
        d.status, d.fixed_by, d.fixed_at = e.OPEN, None, None
        _note(d, ctx, "reopened", why)
        if d.assignee_id is not None:
            ctx.emit(Assigned(defect=d.id, container=d.container_id, to=d.assignee_id))
    store().defects.save(d)
    ctx.changed("defects.defect", resource=d.id)
    return d


def withdraw(ctx: Context, key: Any, reason: Any) -> e.Defect:
    d = get(ctx, key, lock=True)
    if d.status not in (e.OPEN, e.FIXED):
        raise Refused(f"defect_{d.status}")
    d.status = e.WITHDRAWN
    _note(d, ctx, "withdrawn", rules.text(reason, "reason", 1000, needed=True))
    store().defects.save(d)
    ctx.changed("defects.defect", resource=d.id)
    return d


def overdue(ctx: Context, d: e.Defect) -> bool:
    return d.status == e.OPEN and d.due_on is not None and d.due_on < local_today(ctx)


def summary(ctx: Context, rows: list[e.Defect]) -> dict[str, Any]:
    live = [d for d in rows if d.status in (e.OPEN, e.FIXED)]
    return {"total": len(rows), "by_status": dict(sorted(Tally(d.status for d in rows).items())),
            "open_by_trade": dict(sorted(Tally(d.trade or "-" for d in live).items())),
            "open_by_priority": {p: n for p in e.PRIORITIES if (n := sum(1 for d in live if d.priority == p))},
            "overdue": sum(1 for d in rows if overdue(ctx, d)), "disputed": sum(1 for d in live if d.disputed),
            "unassigned": sum(1 for d in live if d.assignee_id is None)}
