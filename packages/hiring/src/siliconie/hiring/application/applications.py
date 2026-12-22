"""Candidates and their applications, through an opening's stages until hired, rejected or withdrawn."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.identity.interface import api as identity
from siliconie.kernel import Context, new_id

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import openings
from .events import Applied, Hired, Moved
from .ports import as_uuid, hirers, now, store


# -- candidates -----------------------------------------------------------------------------------------------------
def candidate(ctx: Context, candidate_id: Any) -> e.Candidate:
    found = store().candidates.get(as_uuid(candidate_id, "id") or new_id())
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_candidate")
    return found


def _details(c: e.Candidate, given: dict[str, Any]) -> None:
    if "name" in given:
        c.name = rules.text(given["name"], "name", 200, needed=True)
    if "email" in given:
        c.email = rules.email(given["email"])
    if "phone" in given:
        c.phone = rules.phone(given["phone"])
    if "source" in given:
        c.source = rules.text(given["source"], "source", 100)
    if "links" in given:
        c.links = rules.strings(given["links"], "links", 10, 500)
    if "note" in given:
        c.note = rules.text(given["note"], "note", 5000)
    if not c.email and not c.phone and not c.person_id:
        raise Rejected("email", "email_or_phone_needed")


def add_candidate(ctx: Context, given: dict[str, Any], *, place: UUID | None = None,
                  person: UUID | None = None, keep: bool = False) -> e.Candidate:
    """A candidate, or the one this place already has with the same email or account, brought up to date unless
    ``keep``: someone signed out naming another's email adds an application, but changes nothing of theirs."""
    where = place or ctx.container.id
    email = rules.email(given.get("email"))
    found = (store().candidates.find(where, person=person) if person else None) or \
        (store().candidates.find(where, email=email) if email else None)
    if found is None:
        found = e.Candidate(id=new_id(), container_id=where, name="", person_id=person, created_at=now())
        made = True
    else:
        made = False
        found.person_id = found.person_id or person
        if keep:
            return found
    _details(found, given)
    (store().candidates.add if made else store().candidates.save)(found)
    return found


def change_candidate(ctx: Context, candidate_id: Any, given: dict[str, Any]) -> e.Candidate:
    c = candidate(ctx, candidate_id)
    _details(c, given)
    store().candidates.save(c)
    return c


# -- applications ---------------------------------------------------------------------------------------------------
def application(ctx: Context, application_id: Any, *, lock: bool = False) -> e.Application:
    key = as_uuid(application_id, "id") or new_id()
    found = (store().applications.locked if lock else store().applications.get)(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_application")
    return found


def _answers(o: e.Opening, given: Any) -> list[dict[str, str]]:
    said = given if isinstance(given, list) else []
    out = []
    for i, q in enumerate(o.questions):
        answer = said[i] if i < len(said) else ""
        out.append({"question": q, "answer": rules.text(answer, "answers", 5000)})
    return out


def apply(ctx: Context, o: e.Opening, c: e.Candidate, given: dict[str, Any], *, by_staff: bool) -> e.Application:
    if not by_staff and not openings.is_open(o):
        raise Refused("opening_not_open")
    if o.status in (e.FILLED, e.CLOSED):
        raise Refused("opening_closed")
    if store().applications.find(o.id, c.id) is not None:
        raise Refused("already_applied")
    a = e.Application(id=new_id(), container_id=o.container_id, opening_id=o.id, candidate_id=c.id,
                      stage=o.stages[0], answers=_answers(o, given.get("answers")),
                      cover_note=rules.text(given.get("cover_note"), "cover_note", 5000), applied_at=now())
    a.history.append({"to": a.stage, "by": str(ctx.actor.id) if by_staff else "", "at": a.applied_at.isoformat(),
                      "note": "added by staff" if by_staff else "applied"})
    store().applications.add(a)
    ctx.emit(Applied(application=a.id, opening=o.id, container=o.container_id, manager=o.hiring_manager_id))
    return a


def _step(ctx: Context, a: e.Application, *, stage: str | None = None, status: str | None = None,
          note: str = "") -> e.Application:
    if a.status != e.ACTIVE:
        raise Refused("application_closed")
    if stage is not None:
        a.stage = stage
    if status is not None:
        a.status, a.closed_at = status, now()
    a.history.append({"to": status or stage, "by": str(ctx.actor.id), "at": now().isoformat(), "note": note})
    store().applications.save(a)
    ctx.emit(Moved(application=a.id, container=a.container_id, stage=a.stage, status=a.status))
    return a


def move(ctx: Context, application_id: Any, stage: Any, note: Any = "") -> e.Application:
    a = application(ctx, application_id, lock=True)
    o = store().openings.get(a.opening_id)
    if stage not in o.stages:
        raise Rejected("stage", "no_such_stage")
    if stage == a.stage:
        return a
    return _step(ctx, a, stage=stage, note=rules.text(note, "note", 1000))


def reject(ctx: Context, application_id: Any, reason: Any) -> e.Application:
    a = application(ctx, application_id, lock=True)
    a.reason = rules.text(reason, "reason", 1000, needed=True)
    for x in store().offers.of_application(a.id):
        if x.status in (e.DRAFT, e.SENT):
            x.status = e.WITHDRAWN
            store().offers.save(x)
    return _step(ctx, a, status=e.REJECTED, note=a.reason)


def withdraw(ctx: Context, application_id: Any, reason: Any) -> e.Application:
    a = store().applications.locked(as_uuid(application_id, "id") or new_id())
    c = store().candidates.get(a.candidate_id) if a else None
    if a is None or c is None or c.person_id != ctx.actor.id:
        raise Refused("no_such_application")
    a.reason = rules.text(reason, "reason", 1000)
    return _step(ctx, a, status=e.WITHDRAWN, note=a.reason or "withdrawn")


def hire(ctx: Context, application_id: Any, note: Any = "") -> tuple[e.Application, bool]:
    """Hired, once they accepted an offer. With employment and an account, they are taken on in the opening's
    position from the offer's start day: whether they were is the second value."""
    a = application(ctx, application_id, lock=True)
    accepted = [x for x in store().offers.of_application(a.id) if x.status == e.ACCEPTED]
    if not accepted:
        raise Refused("no_accepted_offer")
    o = store().openings.locked(a.opening_id)
    c = store().candidates.get(a.candidate_id)
    _step(ctx, a, status=e.HIRED, note=rules.text(note, "note", 1000) or "hired")
    taken = False
    if c.person_id is not None:
        taken = any([h.hire(ctx, c.person_id, o.position_id, accepted[0].start_on) for h in hirers()])
    if store().applications.hired(o.id) >= o.headcount:
        o.status = e.FILLED
        store().openings.save(o)
    ctx.emit(Hired(application=a.id, opening=o.id, container=a.container_id, person=c.person_id))
    return a, taken


def mine(person: UUID) -> list[e.Application]:
    return store().applications.of_candidates([c.id for c in store().candidates.everywhere(person)])


def self_apply(ctx: Context, opening_id: Any, given: dict[str, Any]) -> e.Application:
    """Anyone applying to a public, open opening; signed in, their account is the candidate's."""
    found = store().openings.get(as_uuid(opening_id, "opening") or new_id())
    if found is None or not found.public or not openings.is_open(found):
        raise Refused("no_such_opening")
    person = None if ctx.actor.anonymous else ctx.actor.id
    details = {k: given[k] for k in ("name", "email", "phone", "links") if k in given}
    if person is not None and not details.get("name"):
        details["name"] = next(iter(identity.actors([person]).values())).display_name
    details["source"] = given.get("source") or "jobs page"
    c = add_candidate(ctx, details, place=found.container_id, person=person, keep=person is None)
    return apply(ctx, found, c, given, by_staff=False)
