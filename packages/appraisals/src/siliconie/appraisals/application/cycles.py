"""Review cycles and the reviews in them: who writes which, saving and sending them, and who sees what."""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, jobs, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from .events import Asked, Due, Submitted
from .ports import as_uuid, everyone, goals_of, manager_of, now, store, team_of, today

REMIND = "appraisals.cycle.remind"
MOST_PEERS = 5


def cycle(ctx: Context, cycle_id: Any) -> e.Cycle:
    found = store().cycles.get(as_uuid(cycle_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_cycle")
    return found


def _member(ctx: Context, person: Any, field: str) -> UUID:
    who = as_uuid(person, field)
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected(field, "appraisals_not_a_member")
    return who


def _apply(ctx: Context, c: e.Cycle, given: dict[str, Any]) -> None:
    if "name" in given:
        c.name = rules.text(given["name"], "name", 120, needed=True)
    for key in ("start_on", "end_on", "due_on"):
        if given.get(key) is not None:
            setattr(c, key, given[key])
    if c.end_on < c.start_on:
        raise Rejected("end_on", "ends_before_it_starts")
    if "kinds" in given:
        kinds = list(dict.fromkeys(given["kinds"] or []))
        if not kinds or any(k not in e.KINDS for k in kinds):
            raise Rejected("kinds", "invalid_review_kinds")
        c.kinds = kinds
    if "questions" in given:
        c.questions = rules.questions(given["questions"])
    if "scale" in given:
        if given["scale"] not in (3, 4, 5, 10):
            raise Rejected("scale", "invalid_scale")
        c.scale = given["scale"]
    if "people" in given:
        c.people = [str(_member(ctx, p, "people")) for p in dict.fromkeys(given["people"] or [])]


def create(ctx: Context, given: dict[str, Any]) -> e.Cycle:
    for key in ("start_on", "end_on", "due_on"):
        if given.get(key) is None:
            raise Rejected(key, "required")
    c = e.Cycle(id=new_id(), container_id=ctx.container.id, name="", start_on=given["start_on"],
                end_on=given["end_on"], due_on=given["due_on"], created_at=now())
    _apply(ctx, c, {"name": "", **given})
    store().cycles.add(c)
    return c


def change(ctx: Context, cycle_id: Any, given: dict[str, Any]) -> e.Cycle:
    c = cycle(ctx, cycle_id)
    if c.status != e.DRAFT:
        raise Refused("cycle_opened")
    _apply(ctx, c, given)
    store().cycles.save(c)
    return c


def _review(ctx: Context, c: e.Cycle, person: UUID, kind: str, reviewer: UUID | None,
            goals: list[dict[str, Any]]) -> e.Review:
    r = e.Review(id=new_id(), cycle_id=c.id, container_id=c.container_id, person_id=person, kind=kind,
                 reviewer_id=reviewer, goals=goals)
    store().reviews.add(r)
    if reviewer is not None:
        ctx.emit(Asked(review=r.id, reviewer=reviewer, person=person, container=c.container_id, kind=kind))
    return r


def _plain(goals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: (str(v) if v is not None and not isinstance(v, (str, int, bool)) else v) for k, v in g.items()}
            for g in goals]


def open_cycle(ctx: Context, cycle_id: Any) -> e.Cycle:
    """Open it: each person in it gets a self review and a manager review (as the cycle asks), with their goals
    in the period as they stand. Peers are asked after."""
    c = store().cycles.locked(cycle(ctx, cycle_id).id)
    if c.status != e.DRAFT:
        raise Refused("cycle_opened")
    if c.due_on < today():
        raise Rejected("due_on", "due_in_the_past")
    people = [UUID(p) for p in c.people] or everyone(c.container_id)
    if not people:
        raise Refused("nobody_to_review")
    for person in people:
        goals = _plain(goals_of(c.container_id, person, c.start_on, c.end_on))
        if e.SELF in c.kinds:
            _review(ctx, c, person, e.SELF, person, goals)
        if e.MANAGER in c.kinds:
            _review(ctx, c, person, e.MANAGER, manager_of(c.container_id, person), goals)
    c.status, c.opened_at = e.OPEN, now()
    store().cycles.save(c)
    remind_at = datetime.combine(c.due_on - timedelta(days=3), time(6), tzinfo=timezone.utc)
    if remind_at > now():
        jobs.schedule(REMIND, {"id": str(c.id)}, container=c.container_id, at=remind_at,
                      key=f"appraisals:remind:{c.id}")
    return c


def close_cycle(ctx: Context, cycle_id: Any) -> e.Cycle:
    c = store().cycles.locked(cycle(ctx, cycle_id).id)
    if c.status != e.OPEN:
        raise Refused("cycle_not_open")
    c.status, c.closed_at = e.CLOSED, now()
    store().cycles.save(c)
    return c


def remind(ctx: Context, cycle_id: Any) -> int:
    """A few days before a cycle is due, everyone with a review still to write is reminded."""
    c = store().cycles.get(as_uuid(cycle_id, "id") or new_id())
    if c is None or c.status != e.OPEN:
        return 0
    waiting = {r.reviewer_id for r in store().reviews.of_cycle(c.id, status=e.PENDING) if r.reviewer_id}
    for reviewer in waiting:
        ctx.emit(Due(cycle=c.id, reviewer=reviewer, container=c.container_id))
    return len(waiting)


# -- reviews --------------------------------------------------------------------------------------------------------
def review(ctx: Context, review_id: Any) -> e.Review:
    found = store().reviews.get(as_uuid(review_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_review")
    return found


def is_manager(ctx: Context, r: e.Review) -> bool:
    return manager_of(r.container_id, r.person_id) == ctx.actor.id


def visible(ctx: Context, r: e.Review, *, as_staff: bool) -> bool:
    """HR see all; a reviewer their own; a manager their team's; the person their self review and, once sent,
    their manager's. Peers' reviews are not shown to the person."""
    if as_staff or r.reviewer_id == ctx.actor.id or is_manager(ctx, r):
        return True
    return r.person_id == ctx.actor.id and (r.kind == e.SELF or r.kind == e.MANAGER and r.status == e.SUBMITTED)


def seen(ctx: Context, review_id: Any, *, as_staff: bool) -> e.Review:
    r = review(ctx, review_id)
    if not visible(ctx, r, as_staff=as_staff):
        raise Refused("no_such_review")
    return r


def _writable(ctx: Context, review_id: Any, *, as_staff: bool) -> tuple[e.Review, e.Cycle]:
    r = store().reviews.locked(review(ctx, review_id).id)
    if not as_staff and r.reviewer_id != ctx.actor.id:
        raise Refused("no_such_review")
    if as_staff and r.reviewer_id not in (None, ctx.actor.id):
        raise Refused("not_your_review")
    if r.status != e.PENDING:
        raise Refused("review_sent")
    c = store().cycles.get(r.cycle_id)
    if c.status != e.OPEN:
        raise Refused("cycle_not_open")
    return r, c


def save(ctx: Context, review_id: Any, answers: Any, *, as_staff: bool, send: bool = False) -> e.Review:
    """Keep a review's answers; sent, every rating must be answered and it can no longer change. HR may write a
    manager review nobody was found for."""
    r, c = _writable(ctx, review_id, as_staff=as_staff)
    merged = {**r.answers, **(answers or {})} if isinstance(answers, dict) else answers
    r.answers = rules.answers(c, merged, complete=send)
    r.rating = rules.rating(c, r.answers)
    if send:
        r.status, r.submitted_at = e.SUBMITTED, now()
        if r.reviewer_id is None:
            r.reviewer_id = ctx.actor.id
    store().reviews.save(r)
    if send:
        ctx.emit(Submitted(review=r.id, reviewer=r.reviewer_id, person=r.person_id, container=r.container_id,
                           kind=r.kind))
    return r


def assign(ctx: Context, review_id: Any, reviewer: Any) -> e.Review:
    r = store().reviews.locked(review(ctx, review_id).id)
    if r.status != e.PENDING:
        raise Refused("review_sent")
    who = _member(ctx, reviewer, "reviewer")
    if who == r.person_id and r.kind != e.SELF:
        raise Rejected("reviewer", "reviews_themselves")
    r.reviewer_id = who
    store().reviews.save(r)
    ctx.emit(Asked(review=r.id, reviewer=who, person=r.person_id, container=r.container_id, kind=r.kind))
    return r


def ask_peers(ctx: Context, cycle_id: Any, person: Any, peers: Any, *, as_staff: bool) -> list[e.Review]:
    """The person, their manager or HR ask up to five peers to review them."""
    c = cycle(ctx, cycle_id)
    if c.status != e.OPEN:
        raise Refused("cycle_not_open")
    if e.PEER not in c.kinds:
        raise Refused("no_peer_reviews")
    who = as_uuid(person, "person") or ctx.actor.id
    if not as_staff and who != ctx.actor.id and who not in team_of(ctx.container.id, ctx.actor.id):
        raise Refused("no_such_review")
    if not store().reviews.of_cycle(c.id, person=who):
        raise Rejected("person", "not_in_cycle")
    already = {r.reviewer_id for r in store().reviews.of_cycle(c.id, person=who, kind=e.PEER)}
    wanted = [_member(ctx, p, "peers") for p in dict.fromkeys(peers or [])]
    if who in wanted:
        raise Rejected("peers", "reviews_themselves")
    fresh = [p for p in wanted if p not in already]
    if len(already) + len(fresh) > MOST_PEERS:
        raise Refused("too_many_peers")
    goals = store().reviews.of_cycle(c.id, person=who)[0].goals
    return [_review(ctx, c, who, e.PEER, p, goals) for p in fresh]


def respond(ctx: Context, review_id: Any, said: Any) -> e.Review:
    """The person says they read their manager's review, and maybe answers it."""
    r = store().reviews.locked(review(ctx, review_id).id)
    if r.person_id != ctx.actor.id or r.kind != e.MANAGER:
        raise Refused("no_such_review")
    if r.status != e.SUBMITTED:
        raise Refused("review_not_sent")
    if r.acknowledged_at is not None:
        raise Refused("already_acknowledged")
    r.response, r.acknowledged_at = rules.text(said, "response", 4000), now()
    store().reviews.save(r)
    return r


def summary(c: e.Cycle) -> dict[str, Any]:
    found = store().reviews.of_cycle(c.id)
    return {"reviews": len(found), "submitted": sum(r.status == e.SUBMITTED for r in found),
            "without_reviewer": sum(r.reviewer_id is None for r in found),
            "reviewed": len({r.person_id for r in found})}


