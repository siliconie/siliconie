"""A place's cases, for its staff (``manage``)."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, Page, allowed, command, page_of, query

from ..application import cases
from ..application.cases import CONFIDENTIAL
from ..application.ports import refusals, store
from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Rejected
from . import shapes

MANAGE = ["manage"]
READ, WRITE, CONFIGURE = "cases.read", "cases.manage", "cases.configure"
PERMISSIONS = [READ, WRITE, CONFIDENTIAL, CONFIGURE]


def _given(data: Any) -> dict[str, Any]:
    return {f.name: v for f in fields(data) if f.name != "id" and (v := getattr(data, f.name)) is not None}


def _seen_by(ctx: Context) -> UUID | None:
    """None when the caller sees confidential cases too."""
    return None if allowed(ctx, CONFIDENTIAL) else ctx.actor.id


@dataclass
class CaseFilter(Page):
    status: str = ""  # one status; "active" for any not resolved or closed
    priority: str = ""
    category: str = ""
    mine: bool = False  # those the caller handles
    assignee: UUID | None = None
    unassigned: bool = False
    raised_by: UUID | None = None
    subject_type: str = ""  # those about one record: give both
    subject_id: str = ""
    missed: bool = False  # those that missed a target
    text: str = ""  # part of the title, or the number


@query("cases.case.list", permission=READ, audiences=MANAGE)
def case_list(ctx: Context, data: CaseFilter) -> dict[str, Any]:
    """This place's cases, oldest first. Confidential ones only for those who may see them."""
    with refusals():
        if data.priority:
            rules.priority(data.priority)
        if data.status and data.status != "active" and data.status not in e.STATUSES:
            raise Rejected("status", "invalid_case_status")
        statuses = [s for s in e.STATUSES if s not in e.DONE] if data.status == "active" else \
            [data.status] if data.status else []
        out = page_of(ctx, lambda after, limit: store().cases.page(
            ctx.container.id, after, limit, statuses=statuses, priority=data.priority,
            category=rules.category(data.category), assignee=ctx.actor.id if data.mine else data.assignee,
            unassigned=data.unassigned, raised_by=data.raised_by, subject_type=data.subject_type,
            subject_id=data.subject_id, missed=data.missed, text=rules.text(data.text, "text", 100),
            seen_by=_seen_by(ctx)), data, lambda c: c)
    return {**out, "items": shapes.many(ctx, out["items"])}


@query("cases.case.counts", permission=READ, audiences=MANAGE)
def case_counts(ctx: Context) -> dict[str, Any]:
    """Not yet resolved: how many, unassigned, urgent, and past a target."""
    return store().cases.counts(ctx.container.id, _seen_by(ctx))


@dataclass
class One:
    id: UUID | None = None
    number: int | None = None  # or its number here


def _find(ctx: Context, data: One) -> e.Case:
    if data.id is None and data.number is not None:
        found = store().cases.by_number(ctx.container.id, data.number)
        return cases.get(ctx, found.id if found else None)
    return cases.get(ctx, data.id)


@query("cases.case.show", permission=READ, audiences=MANAGE)
def case_show(ctx: Context, data: One) -> dict[str, Any]:
    """One case, with its notes and what happened to it."""
    with refusals():
        c = _find(ctx, data)
    return {**shapes.many(ctx, [c])[0], "notes": shapes.notes(store().notes.of(c.id))}


@dataclass
class Details:
    title: str | None = None
    description: str | None = None
    category: str | None = None  # the place's own, such as billing or grievance
    priority: str | None = None  # low, medium, high or urgent
    confidential: bool | None = None
    subject_type: str | None = None  # what it is about, such as contact
    subject_id: str | None = None


@dataclass
class OpenCase(Details):
    assignee: UUID | None = None  # the member who handles it
    raised_by: UUID | None = None  # the person it came from; the caller unless said


@command("cases.case.open", permission=WRITE, audiences=MANAGE)
def case_open(ctx: Context, data: OpenCase) -> dict[str, Any]:
    """A new case. Its targets come from its priority and the place's setting ``cases.targets``."""
    with refusals():
        return shapes.many(ctx, [cases.raise_case(ctx, _given(data), staff=True)])[0]


@dataclass(kw_only=True)
class UpdateCase(Details):
    id: UUID


@command("cases.case.update", permission=WRITE, audiences=MANAGE)
def case_update(ctx: Context, data: UpdateCase) -> dict[str, Any]:
    """Change what was given. A new priority sets new targets for those not met yet."""
    with refusals():
        return shapes.many(ctx, [cases.change(ctx, data.id, _given(data))])[0]


@dataclass
class Assign:
    id: UUID
    assignee: UUID | None = None  # none: nobody handles it


@command("cases.case.assign", permission=WRITE, audiences=MANAGE)
def case_assign(ctx: Context, data: Assign) -> dict[str, Any]:
    with refusals():
        return shapes.many(ctx, [cases.assign(ctx, data.id, data.assignee)])[0]


@dataclass
class Move:
    id: UUID
    status: str  # open, pending, resolved or closed
    resolution: str = ""  # how it was resolved


@command("cases.case.move", permission=WRITE, audiences=MANAGE)
def case_move(ctx: Context, data: Move) -> dict[str, Any]:
    """new → open, pending or resolved; open ⇄ pending; → resolved → closed; resolved or closed → open again."""
    with refusals():
        return shapes.many(ctx, [cases.move(ctx, data.id, data.status, data.resolution)])[0]


@dataclass
class Escalate:
    id: UUID
    reason: str = ""


@command("cases.case.escalate", permission=WRITE, audiences=MANAGE)
def case_escalate(ctx: Context, data: Escalate) -> dict[str, Any]:
    """Raise its level and tell those to escalate to (setting ``cases.escalate_to``) and its handler."""
    with refusals():
        return shapes.many(ctx, [cases.escalate(ctx, data.id, data.reason)])[0]


@dataclass
class AddNote:
    id: UUID
    text: str


@command("cases.note.add", permission=WRITE, audiences=MANAGE)
def note_add(ctx: Context, data: AddNote) -> dict[str, Any]:
    """A note for staff. The person who raised the case never sees notes; talk to them in its thread."""
    with refusals():
        return shapes.notes([cases.note(ctx, data.id, data.text)])[0]


@query("cases.category.list", permission=READ, audiences=MANAGE)
def category_list(ctx: Context) -> dict[str, Any]:
    """The categories set for this place (setting ``cases.categories``)."""
    found = ctx.settings("cases.categories") or []
    return {"items": [str(c) for c in found] if isinstance(found, list) else []}


OPERATIONS = [case_list, case_counts, case_show, case_open, case_update, case_assign, case_move, case_escalate,
              note_add, category_list]
