"""Filing claims and deciding them."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from siliconie.kernel import Conflict, Context, Forbidden, Invalid, NotFound, new_id
from siliconie.kernel.isolation import system_context
from siliconie.storage.interface import api as storage

from ..domain import entities as e
from ..domain import rules
from . import events as ev
from .ports import as_uuid, now, refusals, store, subject_of

EVIDENCE = "claims.evidence"  # the storage purpose of evidence files
EVIDENCE_LIMITS = (15, ["image/*", "video/*", "application/pdf"])


def _claimant(ctx: Context, subject_type: str, subject_id: str) -> tuple[UUID, str]:
    subject = subject_of(subject_type)
    place = subject.against(subject_id)
    who = subject.claimant(ctx, subject_id) if place is not None else None
    if who not in (e.PERSON, e.PLACE):
        raise Forbidden(code="claim_not_allowed")
    return place, who


def upload(ctx: Context, subject_type: str, subject_id: Any, name: str, content_type: str, size: int
           ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Start uploading evidence for a claim (pictures, a video, a PDF), kept by the place it will be against."""
    place, _ = _claimant(ctx, subject_type, str(subject_id))
    with system_context(place) as there:
        return storage.start(there, name, content_type, size, purpose=EVIDENCE, person=ctx.actor.id,
                             default=EVIDENCE_LIMITS)


def _evidence(place: UUID, person: UUID, file_id: str) -> None:
    with system_context(place) as there:
        try:
            found = storage.file(there, as_uuid(file_id))
        except ValueError:
            found = None
        if found is None or found["purpose"] != EVIDENCE or found["created_by"] != person:
            raise Invalid(fields={"files": "claim_file_unknown"})
        if found["status"] != "ready":
            storage.finish(there, found["id"])


def file(ctx: Context, subject_type: str, subject_id: Any, given: dict[str, Any]) -> e.Claim:
    """File a claim: ``kind``, ``amount``, ``currency``, ``description``, ``files`` (evidence uploaded first)."""
    subject_id = str(subject_id)
    place, who = _claimant(ctx, subject_type, subject_id)
    person = ctx.actor.id
    by_place = ctx.container.id if who == e.PLACE else None
    with refusals():
        c = e.Claim(id=new_id(), container_id=place, subject_type=subject_type, subject_id=subject_id,
                    kind=rules.kind(given.get("kind")), amount=rules.amount(given.get("amount")),
                    currency=rules.currency(given.get("currency") or "TZS"), claimant_person=person,
                    claimant_place=by_place, description=rules.text(given.get("description"), "description", 2000,
                                                                     required=True),
                    files=rules.files(given.get("files")), created_at=now())
    c.subject_label = str(subject_of(subject_type).label(subject_id) or "")[:120]
    worth = subject_of(subject_type).worth(subject_id)
    if worth is not None and (c.currency != worth[1] or c.amount > worth[0]):
        raise Invalid(fields={"amount": "over_claimed"})
    if store().claims.open_for(subject_type, subject_id, None if by_place else person, by_place):
        raise Conflict(code="claim_open_already")
    for f in c.files:
        _evidence(place, person, f)
    store().claims.add(c)
    ctx.emit(ev.ClaimFiled(claim=c.id, place=place, subject_type=subject_type, subject_id=subject_id))
    return c


def get(claim_id: Any, *, place: UUID | None = None, person: UUID | None = None, by_place: UUID | None = None,
        locked: bool = False) -> e.Claim:
    """A claim: against ``place``, or filed by ``person`` (for themself) or for ``by_place``."""
    try:
        cid = as_uuid(claim_id)
    except ValueError:
        cid = None
    found = (store().claims.locked(cid) if locked else store().claims.get(cid)) if cid else None
    if found is None or (place is not None and found.container_id != place) or \
            (person is not None and (found.claimant_person != person or found.claimant_place is not None)) or \
            (by_place is not None and found.claimant_place != by_place):
        raise NotFound(code="claim_not_found")
    return found


def decide(ctx: Context, claim_id: Any, approve: bool, *, amount: Any = None, decision: str = "") -> e.Claim:
    """Approve (as much as asked, or ``amount``) or reject (saying why) a claim against the place."""
    c = get(claim_id, place=ctx.container.id, locked=True)
    if c.status != e.OPEN:
        raise Conflict(code="claim_decided")
    with refusals():
        c.decision = rules.text(decision, "decision", 1000, required=not approve)
        c.approved_amount = rules.approve(c, amount) if approve else None
    c.status = e.APPROVED if approve else e.REJECTED
    c.decided_by, c.decided_at = ctx.actor.id if ctx.actor else None, now()
    store().claims.save(c)
    ctx.emit(ev.ClaimDecided(claim=c.id, place=c.container_id, subject_type=c.subject_type, subject_id=c.subject_id,
                             approved=approve, amount=str(c.approved_amount or 0), currency=c.currency,
                             claimant_person=c.claimant_person, claimant_place=c.claimant_place))
    return c


def pay(ctx: Context, claim_id: Any, reference: str = "") -> e.Claim:
    """Record that the place paid a person the claim it approved. A place's claim is settled between the two
    places instead, through their balance."""
    c = get(claim_id, place=ctx.container.id, locked=True)
    if c.status != e.APPROVED:
        raise Conflict(code="claim_not_approved")
    if c.claimant_person is None or c.claimant_place is not None:
        raise Conflict(code="claim_settled_by_balance")
    if c.paid_at is not None:
        raise Conflict(code="claim_paid_already")
    with refusals():
        c.paid_reference = rules.text(reference, "reference", 120)
    c.paid_at, c.paid_by = now(), ctx.actor.id if ctx.actor else None
    store().claims.save(c)
    ctx.emit(ev.ClaimPaid(claim=c.id, place=c.container_id, claimant_person=c.claimant_person,
                          amount=str(c.approved_amount or 0), currency=c.currency))
    return c


def evidence(c: e.Claim) -> list[dict[str, Any]]:
    """The claim's evidence, each with a short-lived link."""
    found = []
    with system_context(c.container_id) as there:
        for f in c.files:
            shown = storage.file(there, as_uuid(f))
            if shown is not None and shown["status"] == "ready":
                found.append({"id": shown["id"], "name": shown["name"], "content_type": shown["content_type"],
                              **storage.link(there, shown["id"])})
    return found


def about(subject_type: str, subject_id: str) -> list[e.Claim]:
    return store().claims.about(subject_type, subject_id)
