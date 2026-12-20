"""Asking for approval, deciding, and taking a request back."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Context, NotEntitled, allowed, new_id

from siliconie.authority.interface import api as authority

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import flows, people
from .events import RequestFinished, RequestWaiting
from .ports import About, now, store, subject_of

READ = "approvals.read"


def _describe(ctx: Context, subject_type: str, subject_id: str) -> About:
    found = subject_of(subject_type).describe(ctx, subject_id)
    if found is None:
        raise Refused("no_such_approval_subject")
    return found


def ask(ctx: Context, subject_type: str, subject_id: Any, note: str = "") -> e.Request:
    """Ask for something to be approved. Where the place needs no approval for it, it is approved at once."""
    if not authority.licensed(ctx.container.id, "approvals"):
        raise NotEntitled()
    key = rules.text(subject_id, "subject_id", 100, required=True)
    about = _describe(ctx, subject_type, key)
    last = store().requests.latest(ctx.container.id, subject_type, key)
    if last is not None and last.status == e.WAITING:
        raise Refused("approval_waiting")
    if last is not None and last.status == e.APPROVED and last.fingerprint == about.fingerprint:
        raise Refused("approval_given")
    asker = people.person(ctx)
    steps = rules.needed_steps(flows.reaching(ctx, subject_type), about.amount, about.currency)
    barred = list(dict.fromkeys(p for p in (asker, *about.involved) if p is not None))
    request = e.Request(id=new_id(), container_id=ctx.container.id, subject_type=subject_type, subject_id=key,
                        title=about.title.strip()[:300], fingerprint=about.fingerprint, steps=steps,
                        amount=about.amount, currency=about.currency, barred=barred, asked_by=asker,
                        note=rules.text(note, "note", 2000), created_at=now(), step_since=now())
    if not steps:
        request.status, request.finished_at = e.APPROVED, request.created_at
    if not store().requests.add(request):
        raise Refused("approval_waiting")
    if steps:
        _waiting(ctx, request)
    else:
        _finished(ctx, request)
    return request


def _waiting(ctx: Context, request: e.Request) -> None:
    ctx.emit(RequestWaiting(request=request.id, container=request.container_id, subject_type=request.subject_type,
                            subject_id=request.subject_id, step=request.current + 1))


def _finished(ctx: Context, request: e.Request) -> None:
    """Tell the owning package, then everyone else. The record is kept before: the package may look at it."""
    if request.status != e.WITHDRAWN:
        subject = subject_of(request.subject_type)
        tell = subject.approved if request.status == e.APPROVED else subject.rejected
        tell(ctx, request.subject_id, request)
    ctx.emit(RequestFinished(request=request.id, container=request.container_id, subject_type=request.subject_type,
                             subject_id=request.subject_id, status=request.status, asked_by=request.asked_by))


# -- reading --------------------------------------------------------------------------------------------------------
def _sees(ctx: Context, request: e.Request, decided: list[e.Decision]) -> bool:
    who = people.person(ctx)
    if allowed(ctx, READ):
        return True
    if who is None:
        return False
    return (who == request.asked_by or any(d.person_id == who for d in decided)
            or (request.step is not None and who not in request.barred
                and rules.named(request.step, who, people.roles(ctx, who))))


def get(ctx: Context, request_id: UUID, *, lock: bool = False) -> tuple[e.Request, list[e.Decision]]:
    """A request the caller may see, and its decisions."""
    s = store()
    found = s.requests.locked(request_id) if lock else s.requests.get(request_id)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_approval")
    decided = s.decisions.of_request(found.id)
    if not _sees(ctx, found, decided):
        raise Refused("no_such_approval")
    return found, decided


def actions(ctx: Context, request: e.Request, decided: list[e.Decision]) -> list[str]:
    """What the caller may do with it now."""
    who = people.person(ctx)
    if who is None or request.status != e.WAITING:
        return []
    if who == request.asked_by:
        return ["withdraw"]
    try:
        rules.may_decide(request, who, people.roles(ctx, who), decided)
    except Refused:
        return []
    return [e.APPROVE, e.REJECT]


def listed(ctx: Context, status: str, subject_type: str, after: str | None, limit: int) -> list[e.Request]:
    return store().requests.page(ctx.container.id, status, subject_type, after, limit)


def for_me(ctx: Context, after: str | None, limit: int) -> list[e.Request]:
    who = people.person(ctx)
    return [] if who is None else store().requests.waiting_for(ctx.container.id, who, people.roles(ctx, who), after,
                                                               limit)


def by_me(ctx: Context, after: str | None, limit: int) -> list[e.Request]:
    who = people.person(ctx)
    return [] if who is None else store().requests.asked_by(ctx.container.id, who, after, limit)


def latest(ctx: Context, subject_type: str, subject_id: Any) -> e.Request | None:
    return store().requests.latest(ctx.container.id, subject_type, str(subject_id))


def stands(ctx: Context, subject_type: str, subject_id: Any) -> bool:
    """Whether the thing, as it is now, is approved: an approval for what it was before a change does not count."""
    last = latest(ctx, subject_type, subject_id)
    if last is None or last.status != e.APPROVED:
        return False
    about = subject_of(subject_type).describe(ctx, last.subject_id)
    return about is not None and about.fingerprint == last.fingerprint


def wanted(ctx: Context, subject_type: str) -> bool:
    """A flow was set for these, here or above, where approvals can be used."""
    return authority.licensed(ctx.container.id, "approvals") and flows.reaching(ctx, subject_type) is not None


def answers(ctx: Context, subject_type: str, subject_id: Any) -> list[e.Decision]:
    last = latest(ctx, subject_type, subject_id)
    return store().decisions.of_request(last.id) if last is not None else []


# -- deciding -------------------------------------------------------------------------------------------------------
def decide(ctx: Context, request_id: UUID, answer: str, note: str = "") -> tuple[e.Request, list[e.Decision]]:
    if answer not in (e.APPROVE, e.REJECT):
        raise Rejected("answer", "invalid_approval_answer")
    who = people.person(ctx)
    if who is None:
        raise Refused("approval_needs_person")
    request, decided = get(ctx, request_id, lock=True)  # two people deciding at once wait for each other
    rules.may_decide(request, who, people.roles(ctx, who), decided)
    said = rules.text(note, "note", 2000, required=answer == e.REJECT)
    if answer == e.APPROVE:
        about = _describe(ctx, request.subject_type, request.subject_id)
        if who in about.involved:
            raise Refused("approval_own_work")
        if about.fingerprint != request.fingerprint:
            raise Refused("approval_subject_changed")
    made = e.Decision(id=new_id(), request_id=request.id, container_id=request.container_id, person_id=who,
                      step=request.current, answer=answer, note=said, created_at=now())
    store().decisions.add(made)
    decided.append(made)
    request.barred = [*request.barred, who]
    moved = False
    if answer == e.REJECT:
        request.status = e.REJECTED
    elif moved := rules.after_approval(request, decided):
        request.step_since = now()
    if request.status != e.WAITING:
        request.finished_at = now()
    store().requests.save(request)
    if request.status != e.WAITING:
        _finished(ctx, request)
    elif moved:
        _waiting(ctx, request)
    return request, decided


def withdraw(ctx: Context, request_id: UUID) -> tuple[e.Request, list[e.Decision]]:
    """The person who asked takes it back, to change the thing, say."""
    request, decided = get(ctx, request_id, lock=True)
    if request.asked_by is None or request.asked_by != people.person(ctx):
        raise Refused("approval_not_asked_by_you")
    return _withdrawn(ctx, request), decided


def _withdrawn(ctx: Context, request: e.Request) -> e.Request:
    if request.status != e.WAITING:
        raise Refused("approval_finished")
    request.status, request.finished_at = e.WITHDRAWN, now()
    store().requests.save(request)
    _finished(ctx, request)
    return request


def drop(ctx: Context, subject_type: str, subject_id: Any) -> e.Request | None:
    """The owning package takes back what is waiting, because the thing was cancelled, say. None when nothing is."""
    found = store().requests.latest(ctx.container.id, subject_type, str(subject_id), lock=True)
    return _withdrawn(ctx, found) if found is not None and found.status == e.WAITING else None
