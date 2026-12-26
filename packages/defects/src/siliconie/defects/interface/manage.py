"""Defects (``manage``): raising and giving out defects, checking fixes, and liability periods."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import snagging
from ..application.ports import local_today, refusals, store
from ..domain import rules
from . import shapes

MANAGE = ["manage"]
READ, HANDLE, SETUP = "defects.read", "defects.handle", "defects.setup"
PERMISSIONS = [READ, HANDLE, SETUP]


@dataclass
class Raise:
    title: str
    location: str | None = None
    about: dict | None = None  # {"kind": "rentals.unit", "id": "..."}
    trade: str | None = None
    priority: str | None = None  # low, medium, high, urgent
    description: str | None = None
    photos: list[str] | None = None


def given(data: Any) -> dict[str, Any]:
    return {k: getattr(data, k) for k in ("title", "location", "about", "trade", "priority", "description",
                                          "photos") if getattr(data, k) is not None}


@command("defects.defect.raise", permission=HANDLE, audiences=MANAGE)
def defect_raise(ctx: Context, data: Raise) -> dict[str, Any]:
    with refusals():
        return shapes.defect(snagging.raise_defect(ctx, given(data)))


@dataclass
class Assign:
    id: UUID
    assignee: UUID
    due_on: date | None = None
    priority: str | None = None


@command("defects.defect.assign", permission=HANDLE, audiences=MANAGE)
def defect_assign(ctx: Context, data: Assign) -> dict[str, Any]:
    """Give a defect to a member of the place to fix, by a day; giving it again ends a dispute."""
    with refusals():
        return shapes.defect(snagging.assign(ctx, data.id, data.assignee, data.due_on, data.priority))


@dataclass
class Fix:
    id: UUID
    note: str
    photos: list[str] | None = None


@command("defects.defect.fix", permission=HANDLE, audiences=MANAGE)
def defect_fix(ctx: Context, data: Fix) -> dict[str, Any]:
    with refusals():
        return shapes.defect(snagging.fix(ctx, data.id, data.note, data.photos))


@dataclass
class Check:
    id: UUID
    ok: bool = True
    note: str | None = None  # why it is reopened, when not ok


@command("defects.defect.check", permission=HANDLE, audiences=MANAGE)
def defect_check(ctx: Context, data: Check) -> dict[str, Any]:
    """Look at someone else's fix: close the defect, or reopen it with why."""
    with refusals():
        return shapes.defect(snagging.check(ctx, data.id, data.ok, data.note))


@dataclass
class Withdraw:
    id: UUID
    reason: str


@command("defects.defect.withdraw", permission=HANDLE, audiences=MANAGE)
def defect_withdraw(ctx: Context, data: Withdraw) -> dict[str, Any]:
    with refusals():
        return shapes.defect(snagging.withdraw(ctx, data.id, data.reason))


@dataclass
class One:
    id: UUID


@query("defects.defect.show", permission=READ, audiences=MANAGE)
def defect_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        d = snagging.get(ctx, data.id)
        return shapes.defect(d, snagging.overdue(ctx, d))


@dataclass
class Filter:
    status: str | None = None
    about: dict | None = None
    trade: str | None = None
    assignee: UUID | None = None


@query("defects.defect.list", permission=READ, audiences=MANAGE)
def defect_list(ctx: Context, data: Filter) -> dict[str, Any]:
    """Defects with a summary: by status, open ones by trade and priority, overdue, disputed and unassigned."""
    with refusals():
        about = rules.key(rules.about(data.about)) if data.about is not None else None
        rows = store().defects.of(ctx.container.id, status=data.status, about=about, trade=data.trade,
                                  assignee=data.assignee)
        return {"items": [shapes.defect(d, snagging.overdue(ctx, d)) for d in rows[:200]],
                "summary": snagging.summary(ctx, rows)}


@dataclass
class PeriodSet:
    id: UUID | None = None
    about: dict | None = None  # what was handed over; needed for a new period
    name: str | None = None
    handed_over_on: date | None = None  # none: today
    months: int | None = None  # 12 by default
    notes: str | None = None


@command("defects.period.set", permission=SETUP, audiences=MANAGE)
def period_set(ctx: Context, data: PeriodSet) -> dict[str, Any]:
    """The defects liability period after handover: defects raised against it within the period are marked so."""
    with refusals():
        parts = {k: getattr(data, k) for k in ("about", "name", "handed_over_on", "months", "notes")
                 if getattr(data, k) is not None}
        return shapes.period(snagging.set_period(ctx, data.id, parts), local_today(ctx))


@dataclass
class Nothing:
    pass


@query("defects.period.list", permission=READ, audiences=MANAGE)
def period_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    today = local_today(ctx)
    out = []
    for p in store().periods.of(ctx.container.id):
        live = [d for d in store().defects.of(ctx.container.id, status=None, about=rules.key(p.about), trade=None,
                                              assignee=None) if d.status in ("open", "fixed")]
        out.append({**shapes.period(p, today), "open_defects": len(live)})
    return {"items": out}


OPERATIONS = [defect_raise, defect_assign, defect_fix, defect_check, defect_withdraw, defect_show, defect_list,
              period_set, period_list]
