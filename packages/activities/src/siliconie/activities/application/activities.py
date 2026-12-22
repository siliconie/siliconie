"""Keeping a place's activities: planning them, recording what came of them, and reminding their owners."""
from __future__ import annotations

from datetime import timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import ActivityCancelled, ActivityCreated, ActivityDone, ActivityDue
from .ports import as_uuid, now, store, subject_of

REMIND = "activities.activity.remind"


def get(ctx: Context, activity_id: Any) -> e.Activity:
    found = store().activities.get(as_uuid(activity_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_activity")
    return found


def _locked(ctx: Context, activity_id: Any) -> e.Activity:
    get(ctx, activity_id)
    return store().activities.locked(as_uuid(activity_id, "id"))


def about(ctx: Context, subject_type: Any, subject_id: Any) -> tuple[str, str]:
    """What it is about, checked to be a record this place keeps; ("", "") for nothing in particular."""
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
        raise Rejected(field, "activity_not_a_member")


def _apply(ctx: Context, a: e.Activity, given: dict[str, Any]) -> None:
    if "title" in given:
        a.title = rules.text(given["title"], "title", 200, needed=True)
    if "notes" in given:
        a.notes = rules.long_text(given["notes"], "notes")
    if "owner" in given:
        a.owner_id = as_uuid(given["owner"], "owner") or ctx.actor.id
        _member(ctx, a.owner_id, "owner")
    if "people" in given:
        found = list(dict.fromkeys(as_uuid(p, "people") for p in given["people"] or []))
        if len(found) > rules.MOST_PEOPLE:
            raise Rejected("people", "too_many")
        for person in found:
            _member(ctx, person, "people")
        a.people = found
    if "direction" in given:
        a.direction = rules.direction(a.kind, given["direction"])
    if "due_at" in given:
        a.due_at = rules.due(given["due_at"])
    if "minutes" in given:
        a.minutes = rules.minutes(given["minutes"], "minutes", 24 * 60)
    if "remind_minutes" in given:
        a.remind_minutes = rules.minutes(given["remind_minutes"], "remind_minutes", 30 * 24 * 60)
    if a.remind_minutes is not None and a.due_at is None:
        raise Rejected("remind_minutes", "needs_due_at")


def _plan_reminder(a: e.Activity) -> None:
    """A job at the reminder time. It names the due time it was planned for, so a changed one leaves it idle."""
    if a.status != e.OPEN or a.due_at is None or a.remind_minutes is None:
        return
    at = a.due_at - timedelta(minutes=a.remind_minutes)
    if at > now():
        due = a.due_at.astimezone(timezone.utc).isoformat()
        jobs.schedule(REMIND, {"id": str(a.id), "due_at": due}, container=a.container_id, at=at,
                      key=f"activities:remind:{a.id}:{due}:{a.remind_minutes}")


def create(ctx: Context, kind: Any, given: dict[str, Any]) -> e.Activity:
    a = e.Activity(id=new_id(), container_id=ctx.container.id, kind=rules.kind(kind), title="",
                   owner_id=ctx.actor.id, created_by=ctx.actor.id, created_at=now(), updated_at=now())
    a.subject_type, a.subject_id = about(ctx, given.pop("subject_type", ""), given.pop("subject_id", ""))
    done = bool(given.pop("done", False)) or a.kind in rules.NO_DUE
    outcome = given.pop("outcome", None)
    _apply(ctx, a, {"title": "", **given})
    if done:
        a.status, a.done_at, a.done_by = e.DONE, now(), ctx.actor.id
        a.outcome = rules.long_text(outcome, "outcome", 2000)
        a.remind_minutes = None
    store().activities.add(a)
    ctx.emit(ActivityCreated(activity=a.id, container=a.container_id, kind=a.kind, subject_type=a.subject_type,
                             subject_id=a.subject_id))
    if done:
        ctx.emit(ActivityDone(activity=a.id, container=a.container_id, kind=a.kind, subject_type=a.subject_type,
                              subject_id=a.subject_id))
    _plan_reminder(a)
    return a


def change(ctx: Context, activity_id: Any, given: dict[str, Any]) -> e.Activity:
    a = _locked(ctx, activity_id)
    rules.may_change(a)
    was = (a.due_at, a.remind_minutes)
    _apply(ctx, a, given)
    a.updated_at = now()
    store().activities.save(a)
    if (a.due_at, a.remind_minutes) != was:
        _plan_reminder(a)
    return a


def finish(ctx: Context, activity_id: Any, outcome: Any) -> e.Activity:
    """Done, with what came of it. Done twice, the first stands."""
    a = _locked(ctx, activity_id)
    if a.status == e.DONE:
        return a
    rules.may_change(a)
    a.status, a.done_at, a.done_by, a.updated_at = e.DONE, now(), ctx.actor.id, now()
    a.outcome = rules.long_text(outcome, "outcome", 2000)
    store().activities.save(a)
    ctx.emit(ActivityDone(activity=a.id, container=a.container_id, kind=a.kind, subject_type=a.subject_type,
                          subject_id=a.subject_id))
    return a


def cancel(ctx: Context, activity_id: Any, reason: Any) -> e.Activity:
    a = _locked(ctx, activity_id)
    rules.may_change(a)
    a.status, a.done_at, a.done_by, a.updated_at = e.CANCELLED, now(), ctx.actor.id, now()
    a.outcome = rules.text(reason, "reason", 500)
    store().activities.save(a)
    ctx.emit(ActivityCancelled(activity=a.id, container=a.container_id))
    return a


def reopen(ctx: Context, activity_id: Any) -> e.Activity:
    """Open again: one done by mistake, or one cancelled that is on after all. What came of it is cleared."""
    a = _locked(ctx, activity_id)
    if a.status == e.OPEN:
        return a
    if a.kind in rules.NO_DUE:
        raise Refused("activity_is_a_note")
    a.status, a.done_at, a.done_by, a.outcome, a.updated_at = e.OPEN, None, None, "", now()
    store().activities.save(a)
    _plan_reminder(a)
    return a


def remind(ctx: Context, activity_id: UUID, due_at: str) -> str:
    """Run by a job. Nothing is said about one that was done, cancelled or moved."""
    a = store().activities.get(activity_id)
    if a is None or a.status != e.OPEN or a.due_at is None or a.due_at != rules.due(due_at):
        return "idle"
    ctx.emit(ActivityDue(activity=a.id, container=a.container_id, owner=a.owner_id, due_at=a.due_at))
    return "reminded"


def move_subject(subject_type: str, old: str, new: str) -> int:
    """Activities about one record are about another from now on, such as when two contacts are merged."""
    found = store().activities.of_subject(subject_type, str(old))
    for a in found:
        a.subject_id, a.updated_at = str(new), now()
        store().activities.save(a)
    return len(found)
