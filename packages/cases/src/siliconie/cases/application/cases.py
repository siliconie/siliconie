"""Keeping a place's cases: raising them, handling them, keeping to their targets, and escalating."""
from __future__ import annotations

from datetime import timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, allowed, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import CaseAssigned, CaseEscalated, CaseMoved, CaseOpened
from .ports import as_uuid, now, store, subject_of

CHECK = "cases.case.check"
CONFIDENTIAL = "cases.confidential"


def sees(ctx: Context, c: e.Case) -> bool:
    """Whether the caller may see it here: any case, or a confidential one they handle or raised, or may see."""
    if not c.confidential or ctx.actor.system:
        return True
    return ctx.actor.id in (c.assignee_id, c.raised_by) or allowed(ctx, CONFIDENTIAL)


def get(ctx: Context, case_id: Any, *, raised: bool = False) -> e.Case:
    """One of this place's cases the caller may see; with ``raised``, only one they raised themself."""
    found = store().cases.get(as_uuid(case_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id or not sees(ctx, found) or (
            raised and found.raised_by != ctx.actor.id):
        raise Refused("no_such_case")
    return found


def _locked(ctx: Context, case_id: Any, **kw: Any) -> e.Case:
    get(ctx, case_id, **kw)
    return store().cases.locked(as_uuid(case_id, "id"))


def _log(c: e.Case, kind: str, text: str, by: UUID | None) -> None:
    store().notes.add(e.Note(id=new_id(), case_id=c.id, author_id=by, text=text, kind=kind, created_at=now()))


def _plan_checks(c: e.Case) -> None:
    """A job at each target. It names the time it was planned for, so a changed one leaves it idle."""
    for target, at, met in ((e.RESPOND, c.respond_by, c.responded_at), (e.RESOLVE, c.resolve_by, c.resolved_at)):
        if at is not None and met is None:
            when = at.astimezone(timezone.utc).isoformat()
            jobs.schedule(CHECK, {"id": str(c.id), "target": target, "at": when}, container=c.container_id,
                          at=max(at, now()), key=f"cases:check:{c.id}:{target}:{when}")


def about(ctx: Context, subject_type: Any, subject_id: Any) -> tuple[str, str]:
    kind, key = str(subject_type or "").strip(), str(subject_id or "").strip()
    if not kind and not key:
        return "", ""
    if not kind or not key or len(key) > 100:
        raise Rejected("subject_id" if kind else "subject_type", "required")
    if subject_of(kind).place(ctx, key) != ctx.container.id:
        raise Rejected("subject_id", "no_such_subject")
    return kind, key


def _member(ctx: Context, person: UUID | None, field: str) -> None:
    if person is not None and not containers.is_member(person, ctx.container.id, through_ancestors=True):
        raise Rejected(field, "case_not_a_member")


def raise_case(ctx: Context, given: dict[str, Any], *, staff: bool) -> e.Case:
    """A new case. Staff may say who handles it, what it is about and who raised it; a member raising their own
    is its raiser, and says only what, how urgent and whether it is confidential."""
    at = now()
    c = e.Case(id=new_id(), container_id=ctx.container.id, number=store().cases.next_number(ctx.container.id),
               title=rules.text(given.get("title"), "title", 200, needed=True),
               description=rules.long_text(given.get("description"), "description"),
               category=rules.category(given.get("category")), priority=rules.priority(given.get("priority") or
                                                                                    e.MEDIUM),
               confidential=bool(given.get("confidential")), raised_by=ctx.actor.id, created_by=ctx.actor.id,
               created_at=at, updated_at=at)
    if staff:
        c.subject_type, c.subject_id = about(ctx, given.get("subject_type"), given.get("subject_id"))
        if "raised_by" in given:
            c.raised_by = as_uuid(given["raised_by"], "raised_by")
        c.assignee_id = as_uuid(given.get("assignee"), "assignee")
        _member(ctx, c.assignee_id, "assignee")
    rules.plan(c, ctx.settings("cases.targets"), at)
    store().cases.add(c)
    ctx.emit(CaseOpened(case=c.id, container=c.container_id, number=c.number, priority=c.priority,
                        confidential=c.confidential, subject_type=c.subject_type, subject_id=c.subject_id))
    if c.assignee_id:
        ctx.emit(CaseAssigned(case=c.id, container=c.container_id, assignee=c.assignee_id, by=ctx.actor.id))
    _plan_checks(c)
    return c


def contact(ctx: Context, given: dict[str, Any], person: Any = None) -> e.Case:
    """A message sent through a place's public contact form, as a new case. ``ctx`` is in the place; ``person`` is
    whoever sent it when signed in."""
    at = now()
    who = rules.contact(given)
    c = e.Case(id=new_id(), container_id=ctx.container.id, number=store().cases.next_number(ctx.container.id),
               title=rules.text(given.get("subject") or who["name"], "subject", 200, needed=True),
               description=rules.long_text(given.get("message"), "message"),
               category=rules.category(given.get("category")), priority=e.MEDIUM, raised_by=person,
               created_by=person, created_at=at, updated_at=at, contact=who, channel=e.CONTACT_FORM)
    if not c.description:
        raise Rejected("message", "required")
    rules.plan(c, ctx.settings("cases.targets"), at)
    store().cases.add(c)
    ctx.emit(CaseOpened(case=c.id, container=c.container_id, number=c.number, priority=c.priority,
                        confidential=c.confidential, subject_type="", subject_id=""))
    _plan_checks(c)
    return c


def change(ctx: Context, case_id: Any, given: dict[str, Any]) -> e.Case:
    c = _locked(ctx, case_id)
    rules.may_change(c)
    if "title" in given:
        c.title = rules.text(given["title"], "title", 200, needed=True)
    if "description" in given:
        c.description = rules.long_text(given["description"], "description")
    if "category" in given:
        c.category = rules.category(given["category"])
    if "confidential" in given:
        c.confidential = bool(given["confidential"])
    if "subject_type" in given or "subject_id" in given:
        c.subject_type, c.subject_id = about(ctx, given.get("subject_type", c.subject_type),
                                             given.get("subject_id", c.subject_id))
    replan = "priority" in given and rules.priority(given["priority"]) != c.priority
    if replan:
        c.priority = given["priority"]
        rules.plan(c, ctx.settings("cases.targets"), now())
        _log(c, "priority", c.priority, ctx.actor.id)
    c.updated_at = now()
    store().cases.save(c)
    if replan:
        _plan_checks(c)
    return c


def assign(ctx: Context, case_id: Any, person: Any) -> e.Case:
    c = _locked(ctx, case_id)
    rules.may_change(c)
    who = as_uuid(person, "assignee")
    _member(ctx, who, "assignee")
    if who != c.assignee_id:
        c.assignee_id, c.updated_at = who, now()
        store().cases.save(c)
        _log(c, "assigned", str(who or ""), ctx.actor.id)
        ctx.emit(CaseAssigned(case=c.id, container=c.container_id, assignee=who, by=ctx.actor.id))
    return c


def move(ctx: Context, case_id: Any, to: Any, resolution: Any = "", *, raised: bool = False) -> e.Case:
    """A new status. Resolving keeps how; one resolved or closed opened again is to be resolved anew."""
    c = _locked(ctx, case_id, raised=raised)
    before = c.status
    rules.move(c, str(to or ""), now())
    if c.status == before:
        return c
    if c.status == e.RESOLVED:
        c.resolution = rules.long_text(resolution, "resolution", 5000)
    c.updated_at = now()
    if before in e.DONE and c.status == e.OPEN:
        rules.plan(c, ctx.settings("cases.targets"), now())
    store().cases.save(c)
    _log(c, "status", c.status, ctx.actor.id)
    ctx.emit(CaseMoved(case=c.id, container=c.container_id, before=before, status=c.status))
    if before in e.DONE and c.status == e.OPEN:
        _plan_checks(c)
    return c


def escalate(ctx: Context, case_id: Any, reason: Any, missed: str = "") -> e.Case:
    c = _locked(ctx, case_id)
    rules.may_change(c)
    c.level, c.updated_at = c.level + 1, now()
    store().cases.save(c)
    _log(c, "escalated", rules.text(reason, "reason", 500), None if ctx.actor.system else ctx.actor.id)
    ctx.emit(CaseEscalated(case=c.id, container=c.container_id, level=c.level, missed=missed))
    return c


def check(ctx: Context, case_id: UUID, target: str, at: str) -> str:
    """Run by a job at a target's time: a target missed is kept, and the case escalated."""
    c = store().cases.locked(case_id)
    planned = c.respond_by if c is not None and target == e.RESPOND else c.resolve_by if c is not None else None
    if c is None or planned is None or planned.astimezone(timezone.utc).isoformat() != at or \
            not rules.missed(c, target, now()):
        return "idle"
    if target == e.RESPOND:
        c.respond_missed_at = now()
    else:
        c.resolve_missed_at = now()
    c.level, c.updated_at = c.level + 1, now()
    store().cases.save(c)
    _log(c, "missed", target, None)
    ctx.emit(CaseEscalated(case=c.id, container=c.container_id, level=c.level, missed=target))
    return "escalated"


def note(ctx: Context, case_id: Any, text: Any) -> e.Note:
    """A note for the staff who handle it. The person who raised it never sees notes."""
    c = get(ctx, case_id)
    n = e.Note(id=new_id(), case_id=c.id, author_id=ctx.actor.id,
               text=rules.long_text(text, "text", 10000, needed=True), created_at=now())
    store().notes.add(n)
    return n
