"""The buyer's side until the deadline: writing a tender, publishing it, and what may still happen while it is open.
Every change holds the tender; bids are held after it, never before."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from siliconie.kernel import Context, jobs, new_id

from siliconie.approvals.interface import api as approvals
from siliconie.boq.interface import api as boq
from siliconie.container.interface import api as containers
from siliconie.credentials.interface import api as credentials
from siliconie.identity.interface import api as identity
from siliconie.scoring.interface import api as scoring

from ..domain import entities as e
from ..domain import rules
from ..domain.errors import Refused, Rejected
from . import documents, offers
from .events import (InvitationSent, QuestionAnswered, TenderAmended, TenderCancelled, TenderClosed, TenderClosing,
                     TenderPublished)
from .ports import AWARD, BID, TENDER, as_uuid, now, store

CLOSE = "tender.tender.close"
DAY = timedelta(days=1)


def get(ctx: Context, tender_id: Any, *statuses: str, lock: bool = False) -> e.Tender:
    """A tender of the place, in one of these statuses when any is named."""
    key = as_uuid(tender_id, "no_such_tender")
    found = store().tenders.locked(key) if lock else store().tenders.get(key)
    if found is None or found.container_id != ctx.container.id:
        raise Refused("no_such_tender")
    if statuses and found.status not in statuses:
        raise Refused(f"tender_is_{found.status}")
    return found


def listed(ctx: Context, status: str, after: str | None, limit: int) -> list[e.Tender]:
    return store().tenders.page(ctx.container.id, status, after, limit)


# -- drafts ---------------------------------------------------------------------------------------------------------
def create(ctx: Context, given: dict[str, Any], *, currency: str = "TZS") -> e.Tender:
    """With a new, empty bill to fill in."""
    tender = e.Tender(id=new_id(), container_id=ctx.container.id, title="", created_by=ctx.actor.id, created_at=now())
    _details(ctx, tender, {"title": "", **given})
    bill = boq.create(ctx, {"title": tender.title, "reference": tender.reference, "currency": currency},
                      subject_type=TENDER, subject_id=tender.id)
    tender.bill_id = bill["id"]
    store().tenders.add(tender)
    return tender


def change(ctx: Context, tender_id: Any, given: dict[str, Any]) -> e.Tender:
    tender = get(ctx, tender_id, e.DRAFT, lock=True)
    _details(ctx, tender, given)
    store().tenders.save(tender)
    return tender


def _details(ctx: Context, t: e.Tender, given: dict[str, Any]) -> None:
    for name, most in (("title", 200), ("reference", 60), ("description", 10000), ("security", 1000),
                       ("site_visit", 1000), ("notes", 10000)):
        if name in given:
            setattr(t, name, rules.text(given[name], name, most, required=name == "title"))
    if t.reference and store().tenders.reference_used(t.container_id, t.reference, t.id):
        raise Rejected("reference", "tender_reference_used")
    for name, choices in (("category", e.CATEGORIES), ("visibility", (e.PUBLIC, e.INVITED)),
                          ("method", ("", *e.METHODS))):
        if name in given:
            setattr(t, name, rules.one_of(given[name], name, choices))
    for name in ("closes_at", "questions_until", "site_visit_at"):
        if name in given:
            setattr(t, name, rules.moment(given[name], name))
    if "price_weight" in given:
        t.price_weight = rules.percent(given["price_weight"], "price_weight")
    if "pass_mark" in given:
        t.pass_mark = None if given["pass_mark"] in (None, "") else rules.percent(given["pass_mark"], "pass_mark")
    if "security_amount" in given:
        t.security_amount = rules.money(given["security_amount"], "security_amount")
    if "scorers_needed" in given:
        t.scorers_needed = rules.whole(given["scorers_needed"], "scorers_needed", 1, 50)
    if "validity_days" in given:
        t.validity_days = rules.whole(given["validity_days"], "validity_days", 1, 730)
    if "show_result" in given:
        t.show_result = bool(given["show_result"])
    if "criteria" in given:
        t.criteria = rules.scored(given["criteria"])
        scoring.checked(t.criteria)
    if "needs" in given:
        t.needs = rules.ids(given["needs"], "needs", e.MAX_NEEDS)
        usable = {k["id"] for k in credentials.kinds(ctx) if k["place"] == documents.home(None)}
        if set(t.needs) - usable:  # bidders elsewhere can only hold the platform's kinds
            raise Rejected("needs", "tender_need_unknown")
    if "documents" in given:
        t.documents = documents.keep(ctx, t.container_id, TENDER, t.documents, given["documents"])


def note(ctx: Context, tender_id: Any, text: str) -> e.Tender:
    """The staff's own notes, at any time. Nobody outside sees them."""
    tender = get(ctx, tender_id, lock=True)
    tender.notes = rules.text(text, "notes", 10000)
    store().tenders.save(tender)
    return tender


def remove(ctx: Context, tender_id: Any) -> None:
    """Delete a draft. Its bill stays in boq."""
    tender = get(ctx, tender_id, e.DRAFT, lock=True)
    store().tenders.remove(tender.id)
    documents.drop(tender.container_id, tender.documents)


def publish(ctx: Context, tender_id: Any) -> e.Tender:
    """Freeze the bill and take bids until the deadline."""
    tender = get(ctx, tender_id, e.DRAFT, lock=True)
    rules.may_publish(tender, now())
    scoring.checked(rules.all_criteria(tender))  # with the price among them, or it could never be opened
    if tender.visibility == e.INVITED and not store().invitations.of(tender.id):
        raise Refused("tender_nobody_invited")
    tender.version_id = boq.freeze(ctx, tender.bill_id)["id"]
    tender.status, tender.published_at = e.OPEN, now()
    store().tenders.save(tender)
    _plan(tender)
    ctx.emit(TenderPublished(tender=tender.id, container=tender.container_id, visibility=tender.visibility))
    for x in store().invitations.of(tender.id):
        _sent(ctx, tender, x)
    return tender


def _sent(ctx: Context, tender: e.Tender, x: e.Invitation) -> None:
    ctx.emit(InvitationSent(tender=tender.id, container=tender.container_id, invitation=x.id))


# -- while it is open -----------------------------------------------------------------------------------------------
def _open(ctx: Context, tender_id: Any) -> e.Tender:
    tender = get(ctx, tender_id, e.OPEN, lock=True)
    if not rules.takes_bids(tender, now()):
        raise Refused("tender_is_closed")
    return tender


def amend(ctx: Context, tender_id: Any, text: str, *, files: Any = (), closes_at: datetime | None = None,
          new_bill: bool = False, site_visit_at: datetime | None = None) -> e.Addendum:
    """Tell every bidder something. ``new_bill`` gives them the bill as it is now: bids already submitted go back to
    drafts, with the rates that still fit."""
    tender = _open(ctx, tender_id)
    closes = rules.new_deadline(tender, rules.moment(closes_at, "closes_at"), now(), new_bill=new_bill)
    moved = closes != tender.closes_at
    if site_visit_at is not None:
        tender.site_visit_at = rules.moment(site_visit_at, "site_visit_at")
        rules.visit(site_visit_at, closes, now())
    made = e.Addendum(id=new_id(), tender_id=tender.id, number=len(store().addenda.of(tender.id)) + 1,
                      text=rules.text(text, "text", 10000, required=True), closes_at=closes if moved else None,
                      documents=documents.keep(ctx, tender.container_id, TENDER, [], files), new_bill=new_bill,
                      created_by=ctx.actor.id, created_at=now())
    tender.closes_at = closes
    if new_bill:
        tender.version_id = boq.freeze(ctx, tender.bill_id, made.text[:1000])["id"]
        for bid in store().bids.of(tender.id, e.DRAFT, e.SUBMITTED):
            bid.changed = bid.changed or bid.status == e.SUBMITTED
            offers.back_to_draft(tender, bid)
    store().tenders.save(tender)
    store().addenda.add(made)
    if moved:
        _plan(tender)
    ctx.emit(TenderAmended(tender=tender.id, container=tender.container_id, number=made.number, new_bill=new_bill))
    return made


def invite(ctx: Context, tender_id: Any, *, place: UUID | None = None, person: UUID | None = None) -> e.Tender:
    tender = get(ctx, tender_id, e.DRAFT, e.OPEN, lock=True)
    if (place is None) == (person is None):
        raise Rejected("place", "tender_place_or_person")
    if place is not None:
        found = containers.container_of(place)
        if found is None or not found.active:
            raise Refused("no_such_place")
    elif person not in identity.actors([person]):
        raise Refused("no_such_person")
    if store().invitations.find(tender.id, place, person) is None:
        if len(store().invitations.of(tender.id)) >= e.MAX_INVITED:
            raise Rejected("place", "too_many")
        made = e.Invitation(id=new_id(), tender_id=tender.id, place_id=place, person_id=person)
        store().invitations.add(made)
        if tender.status == e.OPEN:
            _sent(ctx, tender, made)
    return tender


def uninvite(ctx: Context, tender_id: Any, *, place: UUID | None = None, person: UUID | None = None) -> e.Tender:
    """Only before it is published: afterwards they may be bidding."""
    tender = get(ctx, tender_id, e.DRAFT, lock=True)
    found = store().invitations.find(tender.id, place, person)
    if found is not None:
        store().invitations.remove(found.id)
    return tender


def answer(ctx: Context, question_id: Any, text: str) -> e.Question:
    """Every bidder sees it, with the question. Until the deadline it can be corrected."""
    question = store().questions.get(as_uuid(question_id, "no_such_tender_question"))
    if question is None:
        raise Refused("no_such_tender_question")
    _open(ctx, question.tender_id)
    question.answer = rules.text(text, "answer", 10000, required=True)
    question.answered_by, question.answered_at = ctx.actor.id, now()
    store().questions.save(question)
    ctx.emit(QuestionAnswered(tender=question.tender_id, container=ctx.container.id, question=question.id))
    return question


def cancel(ctx: Context, tender_id: Any, reason: str) -> e.Tender:
    """Stop it for good, until the winner has accepted. Bids that were not opened never are."""
    tender = get(ctx, tender_id, *(s for s in e.STATUSES if s not in (e.DRAFT, e.CANCELLED)), lock=True)
    awards = store().awards.of(tender.id)
    if any(a.status == e.ACCEPTED for a in awards):
        raise Refused("tender_award_accepted")
    tender.reason = rules.text(reason, "reason", 2000, required=True)
    if tender.status == e.OPENED:
        scoring.cancel(ctx, TENDER, tender.sheet_id, tender.reason[:1000])
    tender.status, tender.finished_at = e.CANCELLED, now()
    store().tenders.save(tender)
    for a in awards:
        if a.status in (e.PROPOSED, e.GIVEN):
            waiting, a.status, a.finished_at = a.status == e.PROPOSED, e.TAKEN_BACK, now()
            store().awards.save(a)
            if waiting:
                approvals.drop(ctx, AWARD, a.id)
    if tender.opened_at is None:
        for bid in store().bids.of(tender.id, e.SUBMITTED):
            credentials.take_back(tender.container_id, BID, bid.id)
    ctx.emit(TenderCancelled(tender=tender.id, container=tender.container_id))
    return tender


# -- the deadline ---------------------------------------------------------------------------------------------------
def _plan(tender: e.Tender) -> None:
    """A job at the deadline, and one a day before it. Each names the deadline it was planned for, so one that moved
    leaves the old jobs idle."""
    assert tender.closes_at is not None
    at = tender.closes_at.isoformat()
    for closing, when in ((True, tender.closes_at - DAY), (False, tender.closes_at)):
        if when > now():
            jobs.schedule(CLOSE, {"id": str(tender.id), "closes_at": at, "soon": closing}, at=when,
                          container=tender.container_id, key=f"tender:close:{tender.id}:{at}:{closing}")


def on_time(ctx: Context, tender_id: UUID, closes_at: str, soon: bool) -> str:
    """Run by a job."""
    tender = store().tenders.locked(tender_id)
    if tender is None or tender.status != e.OPEN or tender.closes_at is None or \
            tender.closes_at != datetime.fromisoformat(closes_at):
        return "idle"
    if soon:
        ctx.emit(TenderClosing(tender=tender.id, container=tender.container_id))
        return "said"
    if tender.closes_at > now():
        return "idle"
    close(ctx, tender)
    return "closed"


def close(ctx: Context, tender: e.Tender) -> None:
    """The deadline passed. Drafts missed it."""
    tender.status = e.CLOSED
    store().tenders.save(tender)
    for bid in store().bids.of(tender.id, e.DRAFT):
        bid.status = e.MISSED
        store().bids.save(bid)
    ctx.emit(TenderClosed(tender=tender.id, container=tender.container_id))
