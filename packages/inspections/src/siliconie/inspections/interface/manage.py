"""Inspections (``manage``): checklists, inspections against them, and the actions that follow."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, command, query

from ..application import inspecting
from ..application.ports import local_today, refusals, store
from . import shapes

MANAGE = ["manage"]
READ, INSPECT, FOLLOW, SETUP = "inspections.read", "inspections.inspect", "inspections.follow", "inspections.setup"
PERMISSIONS = [READ, INSPECT, FOLLOW, SETUP]


@dataclass
class ChecklistSet:
    id: UUID | None = None
    name: str | None = None
    kind: str | None = None  # safety, quality, hygiene, vehicle, environment, handover, other
    items: list[dict] | None = None  # [{"key", "section", "question", "weight", "critical", "guidance"}]
    pass_mark: int | None = None  # percent, 80 by default
    active: bool | None = None


@command("inspections.checklist.set", permission=SETUP, audiences=MANAGE)
def checklist_set(ctx: Context, data: ChecklistSet) -> dict[str, Any]:
    """Make or change a checklist; changing its items starts a new version, and inspections keep theirs."""
    with refusals():
        given = {k: getattr(data, k) for k in ("name", "kind", "items", "pass_mark", "active")
                 if getattr(data, k) is not None}
        return shapes.checklist(inspecting.set_checklist(ctx, data.id, given))


@dataclass
class Nothing:
    pass


@query("inspections.checklist.list", permission=READ, audiences=MANAGE)
def checklist_list(ctx: Context, data: Nothing) -> dict[str, Any]:
    return {"items": [shapes.checklist(c) for c in store().checklists.of(ctx.container.id)]}


@dataclass
class Start:
    checklist: UUID
    subject: str
    about: dict | None = None  # {"kind": "sitelogs.site", "id": "..."}
    notes: str | None = None


@command("inspections.inspection.start", permission=INSPECT, audiences=MANAGE)
def inspection_start(ctx: Context, data: Start) -> dict[str, Any]:
    with refusals():
        return shapes.inspection(inspecting.start(ctx, data.checklist, data.subject, data.about, data.notes))


@dataclass
class Answer:
    id: UUID
    answers: list[dict]  # [{"key", "answer": pass|fail|na, "note", "photos"}]; a fail says what failed
    notes: str | None = None


@command("inspections.inspection.answer", permission=INSPECT, audiences=MANAGE)
def inspection_answer(ctx: Context, data: Answer) -> dict[str, Any]:
    with refusals():
        return shapes.inspection(inspecting.answer(ctx, data.id, data.answers, data.notes))


@dataclass
class One:
    id: UUID


@command("inspections.inspection.submit", permission=INSPECT, audiences=MANAGE)
def inspection_submit(ctx: Context, data: One) -> dict[str, Any]:
    """Finish an inspection: it is scored, and each failed item becomes an action."""
    with refusals():
        x, made = inspecting.submit(ctx, data.id)
        return shapes.inspection(x, made)


@query("inspections.inspection.show", permission=READ, audiences=MANAGE)
def inspection_show(ctx: Context, data: One) -> dict[str, Any]:
    with refusals():
        x = inspecting.get(ctx, data.id)
        return shapes.inspection(x, store().actions.of_inspection(x.id))


@dataclass
class Filter:
    status: str | None = None
    kind: str | None = None
    about: dict | None = None


@query("inspections.inspection.list", permission=READ, audiences=MANAGE)
def inspection_list(ctx: Context, data: Filter) -> dict[str, Any]:
    about = f'{data.about.get("kind")}:{data.about.get("id")}' if isinstance(data.about, dict) else None
    items = store().inspections.of(ctx.container.id, status=data.status, kind=data.kind, about=about)
    done = [x for x in items if x.status == "submitted"]
    return {"items": [shapes.inspection(x) for x in items],
            "submitted": len(done), "passed": sum(1 for x in done if x.passed),
            "average_score": round(sum(x.score for x in done if x.score is not None) /
                                   max(1, sum(1 for x in done if x.score is not None)), 1) if done else None}


@dataclass
class Assign:
    id: UUID
    owner: UUID
    due_on: date | None = None


@command("inspections.action.assign", permission=FOLLOW, audiences=MANAGE)
def action_assign(ctx: Context, data: Assign) -> dict[str, Any]:
    with refusals():
        return shapes.action(inspecting.assign(ctx, data.id, data.owner, data.due_on))


@dataclass
class Note:
    id: UUID
    note: str


@command("inspections.action.done", permission=FOLLOW, audiences=MANAGE)
def action_done(ctx: Context, data: Note) -> dict[str, Any]:
    with refusals():
        return shapes.action(inspecting.done(ctx, data.id, data.note))


@dataclass
class Verify:
    id: UUID
    ok: bool = True
    note: str | None = None  # why it is reopened, when not ok


@command("inspections.action.verify", permission=FOLLOW, audiences=MANAGE)
def action_verify(ctx: Context, data: Verify) -> dict[str, Any]:
    """Check an action someone else did: verified, or reopened with why."""
    with refusals():
        return shapes.action(inspecting.verify(ctx, data.id, data.ok, data.note))


@dataclass
class Open:
    overdue: bool = False


@query("inspections.actions", permission=READ, audiences=MANAGE)
def actions(ctx: Context, data: Open) -> dict[str, Any]:
    """Actions still open or waiting to be verified, soonest due first; or only the overdue ones."""
    rows = store().actions.open_in(ctx.container.id, before=local_today(ctx) if data.overdue else None)
    return {"items": [shapes.action(a, inspecting.overdue(ctx, a)) for a in rows]}


OPERATIONS = [checklist_set, checklist_list, inspection_start, inspection_answer, inspection_submit,
              inspection_show, inspection_list, action_assign, action_done, action_verify, actions]
