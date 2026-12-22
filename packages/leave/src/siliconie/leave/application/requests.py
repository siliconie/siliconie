"""Asking for leave, deciding it, and cancelling it."""
from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from siliconie.container.interface import api as containers
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import book
from .events import Decided, Requested
from .ports import approver_of, as_uuid, flow, now, store, today

WORKING = [0, 1, 2, 3, 4]


def request(ctx: Context, request_id: Any) -> e.Request:
    found = store().requests.get(as_uuid(request_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_request")
    return found


def working(ctx: Context) -> list[int]:
    return list(ctx.settings("leave.working_days") or WORKING)


def measure(ctx: Context, k: e.Kind, given: dict[str, Any]) -> tuple[Any, Any, bool, bool, Any]:
    start = rules.day(given.get("start_on"), "start_on")
    end = rules.day(given.get("end_on"), "end_on") or start
    if start is None:
        raise Rejected("start_on", "required")
    halves = bool(given.get("start_half")), bool(given.get("end_half"))
    if any(halves) and not k.half_days:
        raise Rejected("start_half", "no_half_days")
    if start.year != end.year:
        raise Rejected("end_on", "spans_years")
    days = rules.count(start, end, start_half=halves[0], end_half=halves[1], working=working(ctx),
                       holidays=book.holidays(ctx.container.id, start, end))
    if days <= 0:
        raise Rejected("end_on", "no_working_days")
    return start, end, halves[0], halves[1], days


def preview(ctx: Context, person: UUID, given: dict[str, Any]) -> dict[str, Any]:
    k = book.kind(ctx, given.get("kind"), usable=True)
    start, end, _, _, days = measure(ctx, k, given)
    stand = book.standing(ctx.container.id, person, k, start.year)
    return {"days": days, "available": stand["available"], "after": stand["available"] - days}


def ask(ctx: Context, person: Any, given: dict[str, Any], *, by_staff: bool = False) -> e.Request:
    """Ask for days off. Staff asking for someone else skip the notice and may approve it at once."""
    who = as_uuid(person, "person")
    if who is None or not containers.is_member(who, ctx.container.id, through_ancestors=True):
        raise Rejected("person", "leave_not_a_member")
    k = book.kind(ctx, given.get("kind"), usable=True)
    start, end, start_half, end_half, days = measure(ctx, k, given)
    if not by_staff and k.notice_days and start < today() + timedelta(days=k.notice_days):
        raise Refused("too_little_notice")
    if not by_staff and not k.notice_days and start < today() - timedelta(days=31):
        raise Refused("too_long_ago")
    if store().requests.overlapping(ctx.container.id, who, start, end):
        raise Refused("overlaps_leave")
    stand = book.standing(ctx.container.id, who, k, start.year, lock=True)
    if stand["available"] < days and not k.may_go_below:
        raise Refused("not_enough_days")
    r = e.Request(id=new_id(), container_id=ctx.container.id, person_id=who, kind_id=k.id, start_on=start,
                  end_on=end, days=days, start_half=start_half, end_half=end_half,
                  reason=rules.text(given.get("reason"), "reason", 1000), created_at=now())
    gate = flow(ctx)
    if gate is not None and not given.get("approve"):
        r.via = e.BY_FLOW
    else:
        r.approver_id = approver_of(ctx.container.id, who)
        r.via = e.BY_MANAGER if r.approver_id else e.BY_STAFF
    store().requests.add(r)
    ctx.emit(Requested(request=r.id, person=who, container=r.container_id, approver=r.approver_id, via=r.via))
    if by_staff and given.get("approve"):
        return decide(ctx, r.id, "approve", given.get("note", ""), as_staff=True)
    if r.via == e.BY_FLOW and gate.ask(ctx, r.id, r.reason) == e.APPROVED:
        return finish(ctx, r.id, e.APPROVED, None, "")
    return r


def finish(ctx: Context, request_id: UUID, status: str, by: UUID | None, note: str) -> e.Request:
    r = store().requests.locked(request_id)
    if r is None or r.status != e.PENDING:
        raise Refused("request_not_pending")
    r.status, r.decided_by, r.decided_at, r.decision_note = status, by, now(), note
    store().requests.save(r)
    ctx.emit(Decided(request=r.id, person=r.person_id, container=r.container_id, status=status, by=by))
    return r


def decide(ctx: Context, request_id: Any, answer: str, note: Any, *, as_staff: bool) -> e.Request:
    """Approve or reject a waiting request: its approver may, or staff with the right to. Nobody decides their own;
    a request in the place's approval flow is decided there."""
    r = request(ctx, request_id)
    if answer not in ("approve", "reject"):
        raise Rejected("answer", "invalid_answer")
    if r.status != e.PENDING:
        raise Refused("request_not_pending")
    if r.person_id == ctx.actor.id:
        raise Refused("own_leave")
    if r.via == e.BY_FLOW:
        raise Refused("decided_in_flow")
    if not as_staff and r.approver_id != ctx.actor.id:
        raise Refused("no_such_request")
    said = rules.text(note, "note", 1000)
    if answer == "reject" and not said:
        raise Rejected("note", "required")
    return finish(ctx, r.id, e.APPROVED if answer == "approve" else e.REJECTED,
                  None if ctx.actor.system else ctx.actor.id, said)


def cancel(ctx: Context, request_id: Any, *, as_staff: bool) -> e.Request:
    """The person takes back a request that waits or has not started yet; staff may cancel any not yet over."""
    r = request(ctx, request_id)
    if not as_staff and r.person_id != ctx.actor.id:
        raise Refused("no_such_request")
    if r.status not in e.HOLDING:
        raise Refused("request_closed")
    if r.status == e.APPROVED and (r.end_on < today() or not as_staff and r.start_on <= today()):
        raise Refused("leave_started")
    if r.via == e.BY_FLOW and r.status == e.PENDING:
        found = flow(ctx)
        if found is not None:
            found.drop(ctx, r.id)
    r = store().requests.locked(r.id)
    r.status, r.decided_at = e.CANCELLED, now()
    r.decided_by = None if ctx.actor.system else ctx.actor.id
    store().requests.save(r)
    ctx.emit(Decided(request=r.id, person=r.person_id, container=r.container_id, status=e.CANCELLED,
                     by=r.decided_by))
    return r
