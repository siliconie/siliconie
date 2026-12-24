"""Working with tasks. The place's staff see and change every task there. Others reach a task as one of the people
doing it (they move it along, tick its checklist and log time), or through what it is part of, when that package
lets them (a project's members)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Assigned, Changed, Due
from .ports import as_uuid, now, scope, store

REMIND = "tasks.task.remind"
WORKER_FIELDS = {"status", "checklist", "position"}  # what the people doing a task may change


def may(ctx: Context, t: e.Task, *, write: bool, staff: bool, fields: set[str] | None = None) -> bool:
    if t.container_id != ctx.container.id:
        return False
    if staff:
        return True
    me = ctx.actor.id
    if t.scope_kind and t.scope_id is not None:
        found = scope(t.scope_kind)
        if found is not None and found.may(t.scope_kind, t.scope_id, me, write):
            return True
    if me in t.assignees:
        return not write or fields is None or fields <= WORKER_FIELDS
    return False


def get(ctx: Context, task_id: Any, *, staff: bool, write: bool = False, lock: bool = False,
        fields: set[str] | None = None) -> e.Task:
    key = as_uuid(task_id, "id")
    t = store().tasks.locked(key) if lock else store().tasks.get(key)
    if t is None or t.container_id != ctx.container.id or not may(ctx, t, write=False, staff=staff):
        raise Refused("no_such_task")
    if write and not may(ctx, t, write=True, staff=staff, fields=fields):
        raise Refused("not_yours_to_change")
    return t


def may_scope(ctx: Context, kind: str, thing: UUID | None, *, write: bool, staff: bool) -> None:
    """Whether someone may list or add tasks in something."""
    if not kind:
        if not staff:
            raise Refused("not_yours_to_change")
        return
    found = scope(kind)
    if found is None or thing is None or found.place_of(kind, thing) != ctx.container.id:
        raise Rejected("scope_id", "no_such_scope")
    if not staff and not found.may(kind, thing, ctx.actor.id, write):
        raise Refused("not_yours_to_change")


def _people(ctx: Context, t: e.Task, given: Any) -> list[UUID]:
    out: list[UUID] = []
    allowed = None
    if t.scope_kind and t.scope_id is not None and scope(t.scope_kind) is not None:
        allowed = set(scope(t.scope_kind).people(t.scope_kind, t.scope_id))
    for p in given or []:
        person = as_uuid(p, "assignees")
        if person in out:
            continue
        if not (containers.is_member(person, ctx.container.id) or (allowed and person in allowed)):
            raise Rejected("assignees", "assignee_not_a_member")
        out.append(person)
    if len(out) > e.MOST_ASSIGNEES:
        raise Rejected("assignees", "too_many_assignees")
    return out


def _depth(parent: e.Task | None) -> int:
    n = 0
    while parent is not None and n <= e.MOST_DEPTH:
        n += 1
        parent = store().tasks.get(parent.parent_id) if parent.parent_id else None
    return n


def _apply(ctx: Context, t: e.Task, given: dict[str, Any]) -> list[UUID]:
    """Sets what was given; answers people newly given the task."""
    added: list[UUID] = []
    if "title" in given:
        t.title = rules.text(given["title"], "title", 300, needed=True)
    if "description" in given:
        t.description = rules.text(given["description"], "description", 20000)
    if given.get("priority") is not None:
        if given["priority"] not in e.PRIORITIES:
            raise Rejected("priority", "invalid_priority")
        t.priority = given["priority"]
    if "assignees" in given:
        before = set(t.assignees)
        t.assignees = _people(ctx, t, given["assignees"])
        added = [p for p in t.assignees if p not in before]
    for k in ("start_on", "due_on"):
        if k in given:
            setattr(t, k, rules.day(given[k], k))
    if "checklist" in given:
        t.checklist = rules.checklist(given["checklist"], t.checklist)
    if "tags" in given:
        t.tags = rules.tags(given["tags"])
    if "estimate_hours" in given:
        t.estimate_hours = rules.hours(given["estimate_hours"])
    if "group_id" in given:
        t.group_id = as_uuid(given["group_id"], "group_id")
    if given.get("position") is not None:
        t.position = max(0, int(given["position"]))
    rules.dates(t)
    return added


def _remind(t: e.Task) -> None:
    if t.due_on is None or t.status not in e.OPEN:
        return
    at = datetime.combine(t.due_on - timedelta(days=1), time(6, 0), tzinfo=timezone.utc)
    if at > now():
        jobs.schedule(REMIND, {"id": str(t.id), "due_on": t.due_on.isoformat()}, container=t.container_id, at=at,
                      key=f"tasks:remind:{t.id}:{t.due_on.isoformat()}")


def create(ctx: Context, given: dict[str, Any], *, staff: bool) -> e.Task:
    parent = None
    if given.get("parent"):
        parent = get(ctx, given["parent"], staff=staff)
        if _depth(parent) >= e.MOST_DEPTH:
            raise Rejected("parent", "too_deep")
    kind = parent.scope_kind if parent else rules.text(given.get("scope_kind"), "scope_kind", 60)
    thing = parent.scope_id if parent else as_uuid(given.get("scope_id"), "scope_id")
    may_scope(ctx, kind, thing, write=True, staff=staff)
    at = now()
    t = e.Task(id=new_id(), container_id=ctx.container.id, title="", scope_kind=kind, scope_id=thing,
               group_id=parent.group_id if parent else None, parent_id=parent.id if parent else None,
               created_by=ctx.actor.id, created_at=at, updated_at=at)
    t.position = store().tasks.last_position(ctx.container.id, kind, thing, e.TODO) + 1
    added = _apply(ctx, t, given)
    if not t.title:
        raise Rejected("title", "required")
    store().tasks.add(t)
    _remind(t)
    if added:
        ctx.emit(Assigned(task=t.id, container=t.container_id, people=added, by=ctx.actor.id))
    ctx.changed("tasks.task", resource=t.id)
    return t


def update(ctx: Context, task_id: Any, given: dict[str, Any], *, staff: bool) -> e.Task:
    fields = {k for k in given if k != "status"} | ({"status"} if "status" in given else set())
    t = get(ctx, task_id, staff=staff, write=True, lock=True, fields=fields)
    due = t.due_on
    status = given.pop("status", None)
    added = _apply(ctx, t, given)
    if status is not None and status != t.status:
        _move(ctx, t, status)
    t.updated_at = now()
    store().tasks.save(t)
    if t.due_on != due:
        _remind(t)
    if added:
        ctx.emit(Assigned(task=t.id, container=t.container_id, people=added, by=ctx.actor.id))
    ctx.changed("tasks.task", resource=t.id)
    return t


def _move(ctx: Context, t: e.Task, status: str) -> None:
    if status not in e.STATUSES:
        raise Rejected("status", "invalid_task_status")
    if status == e.DONE:
        waiting = [n for n in store().tasks.many(store().links.needs(t.id)) if n.status not in (e.DONE, e.CANCELLED)]
        if waiting:
            raise Refused("waiting_on_other_tasks")
        open_under = [c for c in store().tasks.children(t.id) if c.status in e.OPEN]
        if open_under:
            raise Refused("subtasks_open")
    t.status = status
    t.completed_at = now() if status in (e.DONE, e.CANCELLED) else None
    t.position = store().tasks.last_position(t.container_id, t.scope_kind, t.scope_id, status) + 1
    ctx.emit(Changed(task=t.id, container=t.container_id, status=status, by=ctx.actor.id))
    if status in e.OPEN:
        _remind(t)


def remove(ctx: Context, task_id: Any, *, staff: bool) -> None:
    t = get(ctx, task_id, staff=staff, write=True, lock=True)
    if store().tasks.children(t.id):
        raise Refused("task_has_subtasks")
    if store().entries.minutes([t.id]):
        raise Refused("task_has_time")  # keep the record of time spent; cancel it instead
    store().tasks.remove(t.id)
    ctx.changed("tasks.task", resource=t.id)


def link(ctx: Context, task_id: Any, needs_id: Any, *, staff: bool) -> e.Task:
    t = get(ctx, task_id, staff=staff, write=True)
    other = get(ctx, needs_id, staff=staff)
    if other.id == t.id:
        raise Rejected("needs", "task_loop")
    seen, todo = set(), [other.id]
    while todo:  # would other (or anything it waits on) end up waiting on t?
        cur = todo.pop()
        if cur == t.id:
            raise Rejected("needs", "task_loop")
        if cur not in seen:
            seen.add(cur)
            todo.extend(store().links.needs(cur))
    if other.id not in store().links.needs(t.id):
        store().links.add(e.Link(id=new_id(), task_id=t.id, needs_id=other.id))
    ctx.changed("tasks.task", resource=t.id)
    return t


def unlink(ctx: Context, task_id: Any, needs_id: Any, *, staff: bool) -> e.Task:
    t = get(ctx, task_id, staff=staff, write=True)
    if not store().links.remove(t.id, as_uuid(needs_id, "needs")):
        raise Refused("not_waiting_on")
    ctx.changed("tasks.task", resource=t.id)
    return t


def remind(ctx: Context, task_id: Any, due_on: str) -> str:
    t = store().tasks.get(as_uuid(task_id, "id"))
    if t is None or t.status not in e.OPEN or t.due_on is None or t.due_on.isoformat() != due_on or not t.assignees:
        return "skipped"
    ctx.emit(Due(task=t.id, container=t.container_id))
    return "reminded"


# -- time -----------------------------------------------------------------------------------------------------------
def log(ctx: Context, task_id: Any, minutes: Any, *, on: Any = None, note: Any = "", billable: bool = False,
        person: Any = None, staff: bool) -> e.Entry:
    t = get(ctx, task_id, staff=staff, write=True, fields={"status"})
    who = as_uuid(person, "person") if staff and person else ctx.actor.id
    try:
        n = int(minutes)
    except (TypeError, ValueError):
        raise Rejected("minutes", "invalid") from None
    if not 1 <= n <= 24 * 60:
        raise Rejected("minutes", "out_of_range")
    when = rules.day(on, "on") or now().date()
    if when > now().date() + timedelta(days=1):
        raise Rejected("on", "day_in_future")
    x = e.Entry(id=new_id(), container_id=t.container_id, task_id=t.id, person_id=who, on=when, minutes=n,
                note=rules.text(note, "note", 500), billable=bool(billable), created_at=now())
    store().entries.add(x)
    ctx.changed("tasks.task", resource=t.id)
    return x


def unlog(ctx: Context, entry_id: Any, *, staff: bool) -> None:
    x = store().entries.get(as_uuid(entry_id, "id"))
    if x is None or x.container_id != ctx.container.id or (not staff and x.person_id != ctx.actor.id):
        raise Refused("no_such_entry")
    store().entries.remove(x.id)
    ctx.changed("tasks.task", resource=x.task_id)


def today() -> date:
    return now().date()
