"""Checklists, inspections and the actions that follow what failed."""
from __future__ import annotations

from datetime import date
from typing import Any

from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Assigned, Done, Submitted
from .ports import as_uuid, local_today, members, now, store


def set_checklist(ctx: Context, key: Any, given: dict[str, Any]) -> e.Checklist:
    cid = as_uuid(key, "id")
    if cid is None:
        c = e.Checklist(id=new_id(), container_id=ctx.container.id, name="", created_at=now())
    else:
        c = checklist(ctx, cid)
    if "name" in given or cid is None:
        c.name = rules.text(given.get("name", c.name), "name", 120, needed=True)
    if "kind" in given:
        k = str(given["kind"]).strip().lower()
        if k not in e.KINDS:
            raise Rejected("kind", "invalid_checklist_kind")
        c.kind = k
    if "items" in given or cid is None:
        new = rules.items(given.get("items"))
        if cid is not None and new != c.items:
            c.version += 1  # inspections already made keep the version they were made on
        c.items = new
    if "pass_mark" in given:
        c.pass_mark = rules.pass_mark(given["pass_mark"])
    if "active" in given:
        c.active = bool(given["active"])
    (store().checklists.add if cid is None else store().checklists.save)(c)
    ctx.changed("inspections.checklist", resource=c.id)
    return c


def checklist(ctx: Context, key: Any) -> e.Checklist:
    c = store().checklists.get(as_uuid(key, "checklist")) if key else None
    if c is None or c.container_id != ctx.container.id:
        raise Refused("no_such_checklist")
    return c


def get(ctx: Context, key: Any, *, lock: bool = False) -> e.Inspection:
    iid = as_uuid(key, "id")
    x = (store().inspections.locked(iid) if lock else store().inspections.get(iid)) if iid else None
    if x is None or x.container_id != ctx.container.id:
        raise Refused("no_such_inspection")
    return x


def start(ctx: Context, checklist_id: Any, subject: Any, about: Any, notes: Any) -> e.Inspection:
    c = checklist(ctx, checklist_id)
    if not c.active:
        raise Refused("checklist_retired")
    if about is not None and (not isinstance(about, dict) or not str(about.get("kind") or "").strip()
                              or as_uuid(about.get("id"), "about") is None):
        raise Rejected("about", "invalid_about")
    at = now()
    x = e.Inspection(id=new_id(), container_id=c.container_id,
                     number=f"INS-{at.year}-{store().counters.next(c.container_id, at.year):05d}",
                     checklist_id=c.id, checklist_name=c.name, version=c.version, kind=c.kind,
                     items=[{**i, "answer": None, "note": "", "photos": []} for i in c.items],
                     pass_mark=c.pass_mark, subject=rules.text(subject, "subject", 200, needed=True),
                     about={"kind": str(about["kind"]).strip(), "id": str(as_uuid(about["id"], "about"))}
                     if about else {},
                     inspector_id=ctx.actor.id, started_at=at, notes=rules.text(notes, "notes", 2000))
    store().inspections.add(x)
    ctx.changed("inspections.inspection", resource=x.id)
    return x


def _mine(ctx: Context, x: e.Inspection) -> None:
    if x.status != e.OPEN:
        raise Refused("inspection_submitted")
    if x.inspector_id != ctx.actor.id:
        raise Refused("not_your_inspection")


def answer(ctx: Context, key: Any, answers: Any, notes: Any) -> e.Inspection:
    x = get(ctx, key, lock=True)
    _mine(ctx, x)
    if not isinstance(answers, list) or len(answers) > 200:
        raise Rejected("answers", "invalid_inspection_answer")
    by_key = {i["key"]: n for n, i in enumerate(x.items)}
    for given in answers:
        if not isinstance(given, dict) or str(given.get("key") or "").lower() not in by_key:
            raise Rejected("answers", "unknown_checklist_item")
        n = by_key[str(given["key"]).lower()]
        x.items[n] = rules.answer(x.items[n], given)
    if notes is not None:
        x.notes = rules.text(notes, "notes", 2000)
    store().inspections.save(x)
    ctx.changed("inspections.inspection", resource=x.id)
    return x


def submit(ctx: Context, key: Any) -> tuple[e.Inspection, list[e.Action]]:
    """Every item answered: the score and result are worked out, and each failed item becomes an open action."""
    x = get(ctx, key, lock=True)
    _mine(ctx, x)
    if any(i.get("answer") is None for i in x.items):
        raise Refused("inspection_not_finished")
    x.score, x.critical_failed = rules.score(x.items)
    x.passed = x.critical_failed == 0 and (x.score is None or x.score >= x.pass_mark)
    x.status, x.submitted_at = e.SUBMITTED, now()
    store().inspections.save(x)
    made = []
    for i in x.items:
        if i["answer"] == e.FAIL:
            a = e.Action(id=new_id(), container_id=x.container_id, inspection_id=x.id, item_key=i["key"],
                         title=f'{i["question"]}: {i["note"]}'[:300], critical=i["critical"], created_at=now())
            store().actions.add(a)
            made.append(a)
    ctx.emit(Submitted(inspection=x.id, container=x.container_id, passed=bool(x.passed),
                       critical_failed=x.critical_failed))
    ctx.changed("inspections.inspection", resource=x.id)
    return x, made


def action(ctx: Context, key: Any, *, lock: bool = False) -> e.Action:
    aid = as_uuid(key, "id")
    a = (store().actions.locked(aid) if lock else store().actions.get(aid)) if aid else None
    if a is None or a.container_id != ctx.container.id:
        raise Refused("no_such_action")
    return a


def assign(ctx: Context, key: Any, owner: Any, due: Any) -> e.Action:
    a = action(ctx, key, lock=True)
    if a.status != e.TODO:
        raise Refused(f"action_{a.status}")
    who = as_uuid(owner, "owner")
    if who is None or not members().in_place(a.container_id, who):
        raise Rejected("owner", "not_in_this_place")
    try:
        d = due if isinstance(due, date) else date.fromisoformat(str(due)) if due else None
    except ValueError:
        raise Rejected("due_on", "invalid_date") from None
    if d is not None and d < local_today(ctx):
        raise Rejected("due_on", "due_before_today")
    changed = a.owner_id != who
    a.owner_id, a.due_on = who, d
    store().actions.save(a)
    if changed:
        ctx.emit(Assigned(action=a.id, container=a.container_id, owner=who))
    ctx.changed("inspections.action", resource=a.id)
    return a


def mark_done(ctx: Context, a: e.Action, note: Any) -> e.Action:
    if a.status != e.TODO:
        raise Refused(f"action_{a.status}")
    a.status, a.done_by, a.done_at = e.DONE, ctx.actor.id, now()
    a.done_note = rules.text(note, "note", 1000, needed=True)
    store().actions.save(a)
    ctx.emit(Done(action=a.id, container=a.container_id))
    ctx.changed("inspections.action", resource=a.id)
    return a


def done(ctx: Context, key: Any, note: Any) -> e.Action:
    return mark_done(ctx, action(ctx, key, lock=True), note)


def my_done(ctx: Context, key: Any, note: Any) -> e.Action:
    aid = as_uuid(key, "id")
    a = store().actions.locked(aid) if aid else None
    if a is None or a.owner_id != ctx.actor.id:
        raise Refused("no_such_action")
    return mark_done(ctx, a, note)


def verify(ctx: Context, key: Any, ok: bool, note: Any) -> e.Action:
    """Check the work: verified, or reopened with why. Whoever did it never verifies it."""
    a = action(ctx, key, lock=True)
    if a.status != e.DONE:
        raise Refused("action_not_done" if a.status == e.TODO else f"action_{a.status}")
    if a.done_by == ctx.actor.id:
        raise Refused("verify_someone_elses_action")
    if ok:
        a.status, a.verified_by, a.verified_at = e.VERIFIED, ctx.actor.id, now()
    else:
        a.status, a.done_by, a.done_at = e.TODO, None, None
        a.done_note = "Reopened: " + rules.text(note, "note", 900, needed=True)
        if a.owner_id is not None:
            ctx.emit(Assigned(action=a.id, container=a.container_id, owner=a.owner_id))
    store().actions.save(a)
    ctx.changed("inspections.action", resource=a.id)
    return a


def overdue(ctx: Context, a: e.Action) -> bool:
    return a.status == e.TODO and a.due_on is not None and a.due_on < local_today(ctx)
